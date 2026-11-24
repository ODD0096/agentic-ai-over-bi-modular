# Budgeting & FP&A — design (build of spec v2.0, 12 Nov 2026)

The spec is `docs/fpa/BUDGETING_FPA_SPEC_v2.md` (the owner's, verbatim). This file says how it is built in this
repository: where each part lives, the contracts between the parts, and the decisions taken. Status per feature is in
`docs/fpa/FEATURE_IMPLEMENTATION_MATRIX.md`; nothing is claimed there without a command or screenshot that proves it.

## V3.1 implementation upgrade — module-owned Workspaces and verified engines

**This document records the 12 November FP&A implementation baseline; current target/priority:** [root ROADMAP](../../ROADMAP.md) · [Harness V3.1 Technical Upgrade](../architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md) · [nine-Workspace visual and functional blueprint](../product/BUDGETING_FPA_WORKSPACE_BLUEPRINT_V3.md).

The business module `budgeting_fpa` remains the owner of **WS1–WS9** Workspace processes and relevant engines. **WS4 Variance & Commentary** and **WS5 Forecast / Latest Estimate** ship early with engine fixes, using the Work Engine for persisted stages/human gates. The Chief of Staff reads/explains certified results, not a general-purpose budget/workflow start API. **Company Brain is the certified business truth/discovery layer** and can serve approved forecast or variance **values** with source/version; underlying `fpa_*`/warehouse records preserve source transactions and calculation evidence. There is **no requirement for one physical DB per module**.

**Hard correctness gates:** [Variance review](../reviews/2026-11-20T1655Z-variance-engine-review.md) reports 8 P0; [Predictive review](../reviews/2026-11-20-predictive-forecasting-engine-review.md) 2 P0; [Three-Statement review](../reviews/2026-11-20-financial-planning-three-statement-engine-review.md) 4 P0 (all dated 20 Nov, static reviews). Preserve earlier test status in this file but do not claim the new V3 route, module default-deny, certified Brain projector or Opus artifact lifecycle is complete. See [V3 evals](../architecture/CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md).


## 1. Decisions (ADR-FPA)

| ID | Decision | Why |
|---|---|---|
| ADR-FPA-001 | One module folder `modules/budgeting_fpa/` (manifest, contract, bindings, agents, prompts, skills, evals, processes, tests) plus a server package `auto_ontology/server/fpa/` for the stateful parts | The module loader (`modules/_platform`) already reads folders; stateful commands need server code, as Work did |
| ADR-FPA-002 | Source data (GL, balances, PR/PO/GR/invoices, HR aggregates, treasury, external series, operational drivers) stays in the organisation's **warehouse**, read only through its binding (`data/bindings/<tenant>.yaml`) and `packs/tenantdb.query` | One read path for every module; the app never writes a client's books |
| ADR-FPA-003 | Plans, submissions, drivers, scenarios, transfers, settings, peer facts and reviews live in `platform_store` tables `fpa_*`, `tenant_id` first in every key | The app is the planning system of record for what people create in it; tenancy by key as in Work |
| ADR-FPA-004 | Workspaces are Work processes; the seven templates are module process templates (`modules/budgeting_fpa/processes/*.yaml`) | One workflow engine (ADR-WORK-001), one Cockpit, one audit chain |
| ADR-FPA-005 | The post-gate final review is a generic Work extension (`gate_review`, outbox job `postgate_review`); a module adds deterministic controls and a candidate resolver | Every module's gates can use it; the policy, not the agent, decides `next_gate_allowed` |
| ADR-FPA-006 | One deterministic calculation engine in `modules/budgeting_fpa/engine/` (pure Python + numpy/scipy, already pinned) feeds Forecast, Scenarios, Drivers, Workforce and Budget | Spec D16, L1: never arithmetic in the browser or the LLM |
| ADR-FPA-007 | Demo companies Cedarline Group (EUR) and Qarnet Energy Group (AED) are two new tenants with their own warehouse databases `cedarline_group` and `qarnet_energy_group`, generated deterministically from the mock-up seeds (`Finance Intelligence/mockup/api/mockup_api/seed*.py`, `og_data.py`) | Spec D17, M6; the existing tenants (Sahra Gulf Bank, Azirra) keep their modules unchanged (REG-01) |
| ADR-FPA-008 | Peer data: real SEC EDGAR XBRL facts for a small set of US issuers (extracted, **not reviewed** until a person reviews them in the app) and a separate, clearly labelled synthetic peer set for UI fixtures; never mixed, never fictitious figures on a real name | Spec D14, K, M6 |
| ADR-FPA-009 | **Superseded by ADR-FPA-014 (12 Nov 2026).** Was: the four FP&A dashboards are React screens on the module API, not SQL pack tiles | The owner rejected it: no dashboard switcher, a different look, no ✦ Analyse pop-ups, charts not interactive |
| ADR-FPA-009b | Routes: `/dashboards` (the organisation's first dashboard, for FP&A the overview), `/dashboards/planning`, `/dashboards/budget-control`, `/dashboards/actuals-variance`, `/dashboards/peer-benchmarking` (all rendered by the shared `PackDashboard`), `/dashboards/fpa-overview` | Spec B3 proposed routes |
| ADR-FPA-010 | Typed settings `FPAModuleSettings` (Pydantic) in `fpa_settings_version` (append-only versions, reason, actor), separate from the numeric module thresholds | Spec J2 |
| ADR-FPA-011 | Authority: Work business roles (new FP&A roles added) + FP&A permissions; data scope from `fpa_scope` rows (all / entity / business unit / cost centre); **no scope row = no data** | Spec H3 fail-closed |
| ADR-FPA-012 | SEC requests carry a configurable identifying User-Agent (`SEC_EDGAR_USER_AGENT`), at most 5 requests per second (below SEC's 10/s), cached on disk; no request at page load | Spec K6 |
| ADR-FPA-014 | The FP&A dashboards are **provider dashboards of the platform's dashboard engine** (`packs/dashboards.py` `PROVIDERS`, module manifest `provider: fpa`, tiles from `auto_ontology/server/fpa/tiles.py`): the same catalog, switcher, KPI strip, interactive charts, ✦ Analyse pop-up, AI refresh and Home insight cards as every organisation. Tiles are read from the FP&A views within the reader's data scope; the module's tools (Planning tabs, transfers, variance explanations, peer review) sit under the tiles (`components/fpa/Workbench.tsx`, embedded mode). Stored analyses carry the reader's scope key (`who~…`), money is shown in the organisation's currency | Feature parity across organisations; one dashboard system; an analysis written for one data scope is never shown to another |
| ADR-FPA-013 | Amounts are stored in currency units (EUR, AED) with 2 decimals; screens show the company's scale (EUR thousands, AED millions). Engine arithmetic in float64; tie-outs within 0.01 currency units per line | One unit per measure cell (L3), documented tolerance |

## 2. Where the parts live

```
modules/budgeting_fpa/
  module.yaml                     manifest (dashboards, periods, functions)
  data/contract.yaml, erd.mmd     the logical model the module reads from a warehouse
  data/bindings/<tenant>.yaml     cedarline_group, qarnet_energy_group
  data/fixtures/                  generator + plan fixtures (synthetic, labelled)
  engine/                         the calculation engine (pure; tests in engine/tests)
    statements.py                 three statements, workforce roll-forward, driver impact
    scenario.py                   branches, preview, compare/rank
    sensitivity.py                one-way, two-way, stress
    montecarlo.py                 seeded simulation with correlations
    optimize.py                   constraint optimisation (scipy HiGHS)
    budget.py                     spreading, top-down vs bottom-up, availability, commitments, variance bridges
    formula.py                    safe typed formula language (no eval) -> DAG
  peers/                          SEC adapter, KPI catalogue, normalisation, percentiles (tests in peers/tests)
  processes/W01..W07 *.yaml       the seven workspace templates
  forms/*.schema.json             step forms
  agents/, prompts/, skills/, evals/, tests/
auto_ontology/server/fpa/         store, scope, settings, services, router (/api/fpa/...)
auto_ontology/server/work/        + gate_review (post-gate final review), Head override, reopen, step plan
frontend/components/fpa/          Overview, Planning (5 tabs), Budget Control, Actuals & Variance, Peers, popups, wizard
frontend/app/dashboards/...       the routes in ADR-FPA-009b (all PackDashboard)
auto_ontology/server/fpa/tiles.py the dashboards as provider tiles (ADR-FPA-014)
frontend/components/fpa/Workbench.tsx  the module tools under the tiles (embed.tsx: embedded mode)
```

## 3. Warehouse data contract (what a binding must provide)

Amounts in currency units. P&L amounts carry their **effect on profit** (income +, expense −). Balance-sheet
balances are positive for the line's normal side (an asset's balance and a liability's balance are both positive).
Periods are `YYYY-MM` text. Every row carries its source identifiers.

| Entity | Grain | Columns |
|---|---|---|
| `company` | one row | company_id, company_name, reporting_currency, amount_scale (`thousands`/`millions`), fiscal_year_start_month, sector, entity_type |
| `legal_entity` | entity | entity_id, entity_code, entity_name, functional_currency, parent_entity_id, segment |
| `business_unit` | BU | bu_id, entity_id, bu_code, bu_name, owner_email |
| `cost_center` | cost centre | cost_center_id, bu_id, cc_code, cc_name |
| `gl_account` | account | account_id, account_code, account_name, statement (`PL`/`BS`), line (see below), normal_sign (`debit`/`credit`) |
| `fiscal_period` | period | period, period_start, period_end, fiscal_year, status (`closed`/`open`/`future`), closed_at |
| `pl_actual` | period × entity × BU × cost centre × account | period, entity_id, bu_id, cost_center_id, account_id, line, amount, source_system, source_record_id, period_start, currency |
| `bs_balance` | period × entity × account | period, entity_id, account_id, line, balance, source_system, source_record_id, period_start, currency |
| `driver_actual` | period × entity × driver | period, entity_id, driver_code, value, unit, source_system |
| `budget_code` | code | budget_code, cost_center_id, account_id, description |
| `pr_line` | PR line | pr_id, pr_line_no, entity_id, cost_center_id, budget_code, amount, status (`open`/`approved`/`converted`/`cancelled`), created_on, requester_email |
| `po_line` | PO line | po_id, po_line_no, pr_id, pr_line_no, supplier_name, budget_code, amount, status (`open`/`partially_received`/`received`/`closed`/`cancelled`), created_on |
| `goods_receipt` | GR | gr_id, po_id, po_line_no, amount, received_on, reversal_of_gr_id |
| `ap_invoice` | invoice line | invoice_id, po_id, po_line_no, amount, invoice_date, gl_journal_id, status (`posted`/`reversed`) |
| `headcount_monthly` | period × entity × BU × department | period, entity_id, bu_id, department, opening_fte, hires, exits, transfers_in, transfers_out, closing_fte, payroll_cost, benefits_cost, bonus_accrual, bonus_paid, period_start |
| `position` | position (HR-restricted) | position_id, entity_id, bu_id, department, job_title, grade, fte, status (`filled`/`open`/`approved_vacancy`/`frozen`), annual_cost, start_date |
| `debt_facility` | facility | facility_id, entity_id, facility_kind (`term_loan`/`revolver`), limit_amount, drawn_amount, rate_pct, maturity_date, monthly_repayment |
| `fx_rate` | date × pair | rate_date, from_currency, to_currency, rate, source |
| `external_series` | series × period | series_id, series_name, unit, period, value, published_on, source |

`line` values (the engine's canonical lines):
P&L: `revenue`, `cogs`, `personnel`, `other_opex`, `depreciation`, `interest`, `tax`.
BS: `cash`, `ar`, `inventory`, `ppe`, `other_assets`, `ap`, `accrued_payroll`, `debt`, `facility`, `other_liabilities`, `equity`.
Assets: cash, ar, inventory, ppe, other_assets. Liabilities: ap, accrued_payroll, debt, facility, other_liabilities. Equity: equity.

## 4. Plan fixture (seeded into the FP&A store for the demo tenants)

`modules/budgeting_fpa/data/fixtures/plan_<tenant>.json` — synthetic, `"synthetic": true` at the top:

```json
{
  "synthetic": true, "tenant_id": "...", "fixture_version": "fpa-fixture-1", "seed": 20261112,
  "cutoff": "2026-10",
  "policies": {"cash_floor": 0, "tax_rate": 0, "depreciation_rate_annual": 0, "facility_limit": 0, "facility_rate_pct": 0,
               "materiality_pct": 5, "materiality_abs": 0, "pr_reserves_budget": true, "dividend_schedule": {}},
  "drivers": [{"driver_id": "volume", "name": "...", "section": "revenue|cost_inflation|working_capital|capital_financing|workforce|operations",
               "unit": "...", "entity_id": "... or null", "owner_role": "...", "min": 0, "max": 0, "exposure": "revenue",
               "source": "...", "values": {"2026-11": 0}}],
  "workforce_plan": [{"entity_id": "...", "bu_id": "...", "department": "...", "period": "2026-11", "hires": 0, "exits": 0,
                      "transfers_in": 0, "transfers_out": 0, "cost_per_fte_month": 0, "benefits_pct": 0, "bonus_pct": 0}],
  "budgets": [{"plan_id": "FY2026-approved", "fiscal_year": 2026, "status": "approved", "lines": [
                {"entity_id": "...", "bu_id": "...", "cost_center_id": "...", "account_id": "...", "line": "...", "period": "2026-01", "amount": 0, "owner_email": "..."}]},
              {"plan_id": "FY2027-draft", "fiscal_year": 2027, "status": "draft", "targets": [{"bu_id": "...", "line": "revenue", "amount": 0}],
               "submissions": [{"bu_id": "...", "owner_email": "...", "state": "submitted|in_progress|not_started|returned", "due": "2026-11-20"}],
               "lines": []}],
  "capex_plan": [{"entity_id": "...", "period": "2026-11", "amount": 0, "project": "..."}],
  "scenario_presets": [{"name": "Upside", "deltas": [{"driver_id": "...", "period_from": "2027-01", "pct_change": 5}]}],
  "people": [{"email": "...", "name": "...", "roles": ["head_fpa"], "scope": [{"kind": "all"}]}],
  "projects": [{"template": "W05", "title": "Distribution centre automation", "blocked_reason": "..."}]
}
```

## 5. Engine contracts

### 5.1 Three statements (`engine/statements.py`)

```python
@dataclass
class EntityBaseline:
    entity_id: str
    opening: dict[str, float]          # BS lines at the cutoff month end (cash, ar, inventory, ppe, other_assets, ap,
                                       #   accrued_payroll, debt, facility, other_liabilities, equity); must balance
    actuals: dict[str, dict[str, float]]  # closed periods -> P&L lines and BS lines (read-only history)
    drivers: dict[str, dict[str, float]]  # driver_id -> forward period -> value

@dataclass
class Policies:
    cash_floor: float; facility_limit: float; facility_rate_pct: float; debt_rate_pct: float
    tax_rate: float; depreciation_rate_annual: float; auto_repay_facility: bool = True
    bonus_payment_month: int = 3; dividend_schedule: dict[str, float] = {}   # period -> amount

@dataclass
class ModelInput:
    cutoff: str                         # last closed period, e.g. "2026-10"
    periods: list[str]                  # forward periods (default 12 after the cutoff)
    entities: list[EntityBaseline]
    policies: Policies
    workforce: dict[str, dict[str, dict[str, float]]]  # entity -> period -> opening_fte, hires, exits, transfers_in,
                                                       #   transfers_out, cost_per_fte_month, benefits_pct, bonus_pct
    capex: dict[str, dict[str, float]]  # entity -> period -> capex additions
    eliminations: list[dict]            # explicit intercompany rules (may be empty)

def run(inp: ModelInput) -> ModelResult
```

Forward drivers per entity: `volume`, `price` (revenue = volume × price when both exist; else `revenue` given),
`cogs_pct`, `other_opex` (per month), `inflation_pct` (annual, applied to other_opex from its month), `dso_days`,
`dio_days`, `dpo_days`, `scheduled_repayment` (term debt). Workforce gives personnel cost:
`closing_fte = opening + hires − exits + transfers_in − transfers_out`, next opening = closing;
`personnel = avg_fte × cost_per_fte_month × (1 + benefits_pct)`; bonus accrues monthly (`bonus_pct` of salary) into
`accrued_payroll` and is paid in `bonus_payment_month`.

Working capital: `closing_ar = revenue × dso / days_in_month`, `collections = opening_ar + revenue − closing_ar`;
`closing_inventory = cogs × dio / days`, `purchases = closing_inv − opening_inv + cogs`;
`closing_ap = purchases × dpo / days`, `supplier_payments = opening_ap + purchases − closing_ap`.
`depreciation = (opening_ppe + capex/2) × rate / 12`; `interest = opening_debt × debt_rate/12 + opening_facility ×
facility_rate/12`; `tax = max(0, pbt) × tax_rate`.
Cash: `cash_before_financing = opening_cash + cfo + cfi − scheduled_repayment − dividends`; facility draw =
`min(max(0, floor − cbf), limit − opening_facility)`; repay when `auto_repay` and `cbf − floor > 0`; the rest of a gap
is `unfunded_shortfall` (never a plug). `equity_close = equity_open + net_profit − dividends`.

`ModelResult`: per entity and for the group (sum of entities minus eliminations), per period: every P&L line,
`gross_profit`, `ebitda`, `ebit`, `pbt`, `net_profit`; every BS line; CF lines (`cfo`, `cfi`, `cff`, `collections`,
`supplier_payments`, `payroll_paid`, `capex`, `facility_draw`, `facility_repay`, `scheduled_repayment`, `dividends`,
`cash_before_financing`, `unfunded_shortfall`, `net_cash_movement`); workforce (`opening_fte`, `closing_fte`,
`avg_fte`, …); checks `[{"control_id": "bs_balances"|"cash_ties"|"fte_rollforward"|"no_closed_period_change", "status":
"PASS"|"FAIL", "max_abs_diff": x, "where": [...]}]`; `input_hash` (sha256 of the canonical JSON input) and
`engine_version`. Ratios (margins) are recomputed from totals, never averaged.

### 5.2 Scenarios (`engine/scenario.py`)

`Delta = {driver_id, entity_id|None, period_from, new_value|pct_change|abs_change, reason}`.
`preview(inp, deltas) -> {baseline, adjusted, delta, changed_drivers, dependency_path, checks, constraints,
is_official: False, base_hash, result_hash}`; deltas never touch periods ≤ cutoff (FIN-01).
`constraints`: `cash_floor` (min closing cash vs floor per period), `facility_headroom`, `net_debt_to_ebitda` (max from
policy), each `{"status": "PASS"|"BREACH", "worst_period", "value", "limit"}`; scenario `feasible` = no breach and no
unfunded shortfall. `compare(results) -> ranking` by a stated objective with infeasible ones flagged (M05-F08).

### 5.3 Sensitivity, Monte Carlo, optimisation

* `one_way(inp, drivers, pct=±10, kpi=...)` → tornado rows; `two_way(inp, d1, d2, grid)` → grid (M05-F02),
  deterministic, reproducible.
* `monte_carlo(inp, dists, corr, iterations, seed, kpis)` → P5/P50/P95, mean, probability of floor breach,
  convergence (standard error of the mean per KPI), seed and config echoed (M05-F03); correlations via a Gaussian
  copula (Cholesky; a non-positive-definite matrix is refused).
* `optimize(inp, problem)` (scipy `milp`/`linprog` HiGHS): `{objective, variables, bounds, constraints, time_limit}` →
  `{solution_status: OPTIMAL|INFEASIBLE|TIME_LIMIT, values, objective_value, solver_version, explanation}`; never
  relaxes a constraint (M05-F04, FIN-09).

### 5.4 Budget and control (`engine/budget.py`)

* `spread(total, periods, method="even"|"weights"|"profile", weights=None, decimals=2)` — largest-remainder rounding,
  sum equals the total exactly.
* `reconcile_targets(targets, lines)` — top-down target vs bottom-up per BU and line, gap, no plug.
* `availability(approved, transfers, actuals, commitments, pr_policy)` —
  `available = approved + approved_transfers − booked_actuals − open_commitments` with PR reservation by policy.
* `match_commitments(prs, pos, grs, invoices)` — PR → PO → GR → invoice lineage, partial matches, cancellations and
  reversals, `open_commitment` per line never counted twice (FIN-04).
* `variance_bridge(actual, budget, volume/price/mix detail)` — price/volume/mix contributions + residual = total.

**Variance Engine review (20 Nov 2026, 16:55 UTC / 17:55 CET):** [timestamped static code audit and prioritized P0/P1 acceptance backlog](../reviews/2026-11-20T1655Z-variance-engine-review.md). This review covers both the classical engine (`auto_ontology/server/fpa/variance.py`) and the SQL Performance & Variance cockpit (`modules/budgeting_fpa/dashboards/fpa-performance.yaml`). **Open findings; no fixes or runtime tests claimed.**
* `workforce_rollforward(...)` (shared with statements).

## 6. FP&A store (`platform_store`, created by `auto_ontology/server/fpa/store.py`)

`fpa_settings_version`, `fpa_scope`, `fpa_plan` (budget/forecast/outlook versions with status and frozen hash),
`fpa_budget_line`, `fpa_target`, `fpa_submission`, `fpa_driver`, `fpa_driver_value` (append-only changes with old/new
value, reason, actor), `fpa_workforce_plan`, `fpa_capex_plan`, `fpa_scenario`, `fpa_scenario_run`, `fpa_transfer`,
`fpa_variance_case`, `fpa_workspace` (links a Work project/process to its template, scope, period and artifact refs),
`fpa_artifact_snapshot` (frozen candidate versions for gates: kind, ref, content hash, totals), peer tables
`fpa_peer_company`, `fpa_peer_basket`, `fpa_peer_filing`, `fpa_peer_fact`, `fpa_peer_kpi`, `fpa_peer_review`,
`fpa_peer_snapshot`. Append-only triggers on snapshots, driver changes, reviews and published snapshots.

## 7. Work platform extensions

* **Step plan** in `process_instance.setup._plan`: per step key an owner (a real member holding the step's role) and
  a due date; `resolve_assignee` honours the owner when the person still holds the role; SoD still applies.
* **Stages**: steps with the same `stage` label form one stage on the stage line (a business step with its gate).
* **Gates**: a HUMAN_DECISION / HUMAN_APPROVAL step with `gate: {id, name, postgate_review: required, controls: [...],
  hard_controls: [...]}`. Confirming it records the decision (append-only, as before), sets the step to
  `reviewing`, and queues `postgate_review` (idempotency `process:step:decision:policy_version`).
* **Post-gate review** (`work/gate_review.py`): resolves the candidate (module resolver → kind, ref, hash, totals),
  runs the deterministic controls, then the review agent (read/verify/propose, structured findings with evidence
  refs), then the policy: hard control FAIL → `BLOCKER` (not overridable); agent blocker → `BLOCKER` (Head may override
  with reason when the finding is not hard); advisory → `ADVISORY` (Head accepts or sends back); none → `PASS` →
  the route completes. LLM error/timeout → `UNAVAILABLE` (retried, never PASS). Candidate hash or source vintage
  changed before finalising → `STALE` and a new review.
* **FP&A Head**: `fpa:gate:approve:any`, `fpa:gate:override:business`, `fpa:gate:reopen:any`, `fpa:release:authorize`
  on processes of module `budgeting_fpa` within the tenant; SoD exclusions and hard controls still apply.
* **Reopen**: Head reopens a completed gate: the current open step is cancelled (`superseded`), the gate step is
  entered again (new iteration), earlier records stay.

## 8. API (`/api/fpa/...`, FastAPI, tenant + scope enforced on every route)

`GET context` (company, entities, BUs, periods, cutoff, versions, currency/scale, my roles and scope, enabled
dashboards) · `GET overview` (tile previews) · `GET planning/budget|forecast|scenarios|workforce|drivers` ·
`POST budget/lines` (edit draft, CAS) · `POST budget/spread` · `POST budget/submit` · `POST scenarios/preview` ·
`POST scenarios` (save branch) · `POST scenarios/{id}/sensitivity|montecarlo|optimize` · `POST drivers/{id}/test` ·
`POST drivers/{id}/record` · `GET control` · `POST transfers` · `GET variance` · `GET peers` · `GET peers/facts/{id}`
· `POST peers/review` · `GET/PUT admin/settings` · `POST admin/enable|disable` · `GET workspaces/templates` ·
`POST workspaces/suggest` · `POST workspaces` (atomic create, idempotent) · `GET workspaces/{id}` ·
`GET head/queue` · `POST gates/{review}/resolve` (accept advisory / override / send back / reopen).
Errors: `NOT_FOUND`, `ACCESS_DENIED`, `MISSING_INPUT`, `STALE_VERSION`, `NOT_COMPARABLE`, `HARD_CONTROL_FAILED`,
`REVIEW_PENDING`, `RUN_FAILED`, `SOURCE_NOT_LICENSED` in `detail.code`.

## 9. Test mapping

Spec P4 IDs (UI-01…REG-02) map to tests named `test_<id>_...` (pytest) and Playwright specs `fpa-<id>.spec.ts`; the
matrix lists the command and result of each.

## Related architecture: Agent & AI Capability Platform

The complete proposed cross-platform agent/capability architecture, its four execution modes, and the concrete implications for Budgeting & FP&A (Forecast Read vs Run, deterministic Variance, Scenario Preview vs Save, governance, frontend, and phased migration) are documented in [Agent & AI Capability Architecture](../architecture/AGENT_CAPABILITY_ARCHITECTURE.md), sections 1–31. This is a **target design**, not evidence that its new runtime contracts have already been implemented. The existing FP&A ADRs and feature verification matrix remain the implementation baseline.

## Independent Three-Statement Engine review (20 November 2026)

The [independent Financial Planning & Three-Statement Engine review](../reviews/2026-11-20-financial-planning-three-statement-engine-review.md) covers financial statement integrity, opening-balance source completeness, consolidation/eliminations, currency and workforce assumptions, released-outlook immutability, FP&A authorization scopes and Chief of Staff integration. **Review status: OPEN** — static source review; no new automated, database or E2E tests were executed and no application code was changed. The historical `VERIFIED_RUNNING` claims in the implementation matrix must not be treated as closure evidence for the new findings.
