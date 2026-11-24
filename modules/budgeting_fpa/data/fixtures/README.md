# Budgeting & FP&A demo data (SYNTHETIC)

Two **fictional** companies become two organisations with their own warehouse databases (ADR-FPA-007, spec M6):

| Organisation (tenant) | Warehouse database | Currency, shown as | Plan fixture |
|---|---|---|---|
| Cedarline Group (`cedarline_group`) — manufacturing, distribution, retail, services | `cedarline_group` | EUR, thousands | `plan_cedarline_group.json` |
| Qarnet Energy Group (`qarnet_energy_group`) — integrated oil & gas | `qarnet_energy_group` | AED, millions | `plan_qarnet_energy_group.json` |

Everything here is **synthetic demo data, not real financial information**: the companies, people, suppliers, lenders,
market series and FX rates are invented. Brent, CPI, Euribor, diesel and EUR/USD are labelled `SYNTHETIC` in every row;
only the AED/USD peg (3.6725) is a policy constant. Emails use the reserved domains `cedarline.example` and
`qarnet.example`. No person appears in both companies.

Files (this folder and its neighbours):

| File | What it is |
|---|---|
| `generate.py` | The deterministic generator: builds both warehouses in memory, writes the plan fixtures, loads the databases (`--load`), runs the SQL checks (`--check`). Standard library + psycopg (only for `--load`/`--check`). |
| `plan_<tenant>.json` | The plan fixture seeded into the FP&A store (DESIGN section 4). |
| `../contract.yaml`, `../erd.mmd` | The warehouse contract (DESIGN section 3) and its ERD. |
| `../bindings/<tenant>.yaml` | Each organisation's warehouse mapped onto the contract: one `<entity> AS NOT MATERIALIZED (SELECT ...)` CTE per entity. |
| `../../tests/test_data_contract.py` | Offline tests (no database). |

## How to run

```bash
cd ~/tools/auto-ontology
# 1. plan fixtures (no database); the tests fail when the files on disk differ from the generator's output
docker run --rm -v "$PWD":/app -w /app --entrypoint /opt/venv/bin/python auto-ontology:latest \
    modules/budgeting_fpa/data/fixtures/generate.py            # --summary prints counts, checks, projection

# 2. load both warehouses inside the backend container (credentials stay in its environment; never the host's
#    Postgres on localhost:5432). --reset drops and recreates only cedarline_group and qarnet_energy_group.
docker compose exec -T -e DEMO_PG_HOST=postgres auto-ontology python - --load --reset \
    < modules/budgeting_fpa/data/fixtures/generate.py

# 3. the SQL checks below, against the loaded databases (exit code 1 on a failure)
docker compose exec -T -e DEMO_PG_HOST=postgres auto-ontology python - --check \
    < modules/budgeting_fpa/data/fixtures/generate.py

# 4. every binding CTE executes: WITH <binding> SELECT count(*) FROM <entity>, for every entity, both databases
for t in cedarline_group qarnet_energy_group; do
  docker run --rm -v "$PWD":/app -w /app --entrypoint /opt/venv/bin/python auto-ontology:latest -c "
import yaml
c = yaml.safe_load(open('modules/budgeting_fpa/data/contract.yaml'))['entities']
b = yaml.safe_load(open('modules/budgeting_fpa/data/bindings/$t.yaml'))['with']
print(' UNION ALL '.join(f\"SELECT '{e}', count(*) FROM (WITH {b} SELECT {', '.join(s['columns'])} FROM {e}) x\" for e, s in c.items()) + ';')
" | docker exec -i postgres psql -U postgres -d $t -v ON_ERROR_STOP=1 -At
done

# 5. offline tests and lint
docker run --rm -u root -v "$PWD":/app -w /app --entrypoint sh auto-ontology:latest -c "/opt/venv/bin/python -m ensurepip >/dev/null 2>&1; /opt/venv/bin/python -m pip -q install pytest pytest-timeout >/dev/null 2>&1; /opt/venv/bin/python -m pytest -q -p no:cacheprovider --timeout=300 modules/budgeting_fpa/tests/test_data_contract.py"
docker run --rm -v "$PWD":/app -w /app --entrypoint sh auto-ontology:latest -c "/opt/venv/bin/python -m pip -q install ruff >/dev/null 2>&1; /opt/venv/bin/python -m ruff check modules/budgeting_fpa/data modules/budgeting_fpa/tests/test_data_contract.py"
```

Determinism: fixed seed `20261112` (string-seeded `random.Random` per company and purpose), stable ids, no clock;
two runs give identical table rows (sha256 per table) and byte-identical JSON. `fixture_version` is `fpa-fixture-1`.

No read-only database role is created: `dev_tools/gen_azirra_energy.py` creates none for Azirra, and this generator
mirrors it. The app connections are registered separately.

## Warehouse layout (both databases)

Amounts are `numeric(18,2)` in currency units (Cedarline: the seed's EUR thousands x 1,000; Qarnet: the seed's AED
millions x 1,000,000). Column names are ERP-ish; the bindings translate them (and the signs and status codes) into the
contract.

| Table | Grain | Cedarline rows | Qarnet rows | Binding entity |
|---|---|---:|---:|---|
| `erp_master.company` | one row | 1 | 1 | `company` |
| `erp_master.legal_entity` | entity | 4 | 5 | `legal_entity` |
| `erp_master.business_unit` | unit | 5 | 5 | `business_unit` |
| `erp_master.cost_center` | cost centre | 9 | 21 | `cost_center` |
| `erp_master.gl_account` | account | 28 | 21 | `gl_account` |
| `erp_master.fiscal_period` | month, Jan 2025 - Dec 2027 | 36 | 36 | `fiscal_period` |
| `erp_master.budget_code` | cost centre x account | 12 | 21 | `budget_code` |
| `erp_gl.journal_line` | period x entity x unit x cost centre x account (journal id + line) | 638 | 1,298 | `pl_actual` |
| `erp_gl.balance_snapshot` | period x entity x BS account | 1,232 | 1,540 | `bs_balance` |
| `erp_proc.purchase_requisition` | PR line | 61 | 100 | `pr_line` |
| `erp_proc.purchase_order` | PO line | 58 | 98 | `po_line` |
| `erp_proc.goods_receipt` | receipt | 74 | 89 | `goods_receipt` |
| `erp_ap.invoice` | invoice line | 74 | 89 | `ap_invoice` |
| `hr_core.headcount_monthly` | period x entity x unit x department | 132 | 462 | `headcount_monthly` |
| `hr_core.position` | position (HR-restricted) | 619 | 3,464 | `position` |
| `treasury.debt_facility` | facility | 2 | 2 | `debt_facility` |
| `treasury.fx_rate` | month-end x pair | 22 | 22 | `fx_rate` |
| `market.external_series` | series x month | 66 | 44 | `external_series` |
| `ops.driver_actual` | period x entity x driver | 462 | 792 | `driver_actual` |
| **Total** | | **3,535** | **8,110** | 19 entities |

Periods: `fiscal_period` runs Jan 2025 - Dec 2027; closed through **2026-10** (the cutoff, closed 5 days after month
end), **2026-11 open**, later months future. Actuals (journal lines, balances, driver actuals, headcount) exist for
Jan 2025 - Oct 2026 only.

Sign conventions in the warehouse: `journal_line.amount_dc` and `balance_snapshot.closing_dc` are debit positive,
credit negative. The binding turns them into the contract's conventions: `pl_actual.amount = -amount_dc` (income +,
expense -) and `bs_balance.balance` = the balance on the account's normal side. Retained earnings carry the result for
the year, so each entity's balance sheet balances on its own every month.

## Data sources and the mapping seed -> contract

Source seeds (read-only, Finance Intelligence repository): `mockup/api/mockup_api/seed.py` (S), `seed_budget.py` (SB),
`seed_workforce.py` (SW), `seed_capex.py` (SC), `seed_scenarios.py` (SS), `seed_performance.py` (SP), `og_data.py` (OG).
The generator copies every figure it reuses next to its source; it does not import the other repository.

### Cedarline Group

| Seed fact | Where it lands | How |
|---|---|---|
| S company: Cedarline Group, EUR thousands, period Oct 2026 | `company` (`CDL`, `amount_scale = thousands`), cutoff 2026-10 | as is |
| S units u-mfg, u-dist, u-ret, u-svc, u-shs | `business_unit` (ids kept), owners = the seed's submission owners | as is |
| S people (9, names and titles) | plan `people` with FP&A roles and scopes | Daan -> head_fpa + fpa_publisher; Iris -> cfo; Tom -> financial_controller + budget_owner (Shared services); Mei -> fpa_analyst + budget_owner (Services); Sara, Jonas -> budget_owner (their unit); Ruben -> project_owner + budget_owner (Manufacturing, Distribution); Lina -> hr_partner; Noor -> investment_committee |
| S policies pol-mat-pct 5%, pol-mat-abs 50, pol-min-cash 18,000 | plan `policies.materiality_pct`, `materiality_abs` 50,000, `cash_floor` 18,000,000 | x 1,000 |
| S budget_line (13 lines, budget / actual YTD Oct 2026 / prior YTD Oct 2025) | `pl_actual` Jan-Oct 2026 and Jan-Oct 2025, FY2026 approved budget lines | spread to months exactly as SB `budget_month` (WEIGHTS, NOISE); 2025 with its own noise; x 1,000 |
| SP unit_profile.cost (actual YTD) | the cost lines the seed lacks (see synthetic additions) | unit cost minus the seed's lines |
| SB unit_driver (bv-target, bv-draft3), driver (dr-vol-*, dr-price-*, dr-rate-dist, dr-fuel, dr-dso, dr-pay) | forward drivers volume/price 2027, bounds, diesel price, DSO level, pay increase | draft-3 annual volume x seed monthly weights; prices as given (EUR per unit) |
| SB bv-target, submission, bv-sub2, bv-draft3 | FY2027 draft: targets (revenue per unit), submissions (states, due 8 Nov 2026, submitted amounts), lines of the submitted units | Distribution `in_progress`, Shared services `not_started` |
| SB bv-fy26 (approved 12 Dec 2025 by Iris) | FY2026-approved plan header | as is |
| SB commitment PO-4412, PO-4420, PO-4378, PO-4391, PO-4405 (committed / spent) | `po_line` with the seed's PO numbers, suppliers and amounts; invoices and receipts = spent | spent split over months |
| SW wf_movement (597 -> 591; 21 hires, 27 leavers, 3 transfers in/out) and S position (filled FTE per role) | `headcount_monthly` 2026 per department | the movements are placed in months by the seeded RNG |
| S position vacancies, SW wf_requisition | `position` (open, approved_vacancy) with the seed's start dates | one position row per FTE |
| SW wf_policy merit 3.5% from Apr 2027; wf_rate grade D 6.1 k | workforce plan cost per FTE (+3.5% from 2027-04), maintenance engineers' cost | |
| SC cx_quarter actuals, cx_flow 2025, cx forecasts, cx_benefit | capex actuals (PPE roll-forward), capex plan, DC automation's phase-2 request and unverified benefits | quarter amounts spread evenly over the quarter's months |
| S capex / project pr-dc (blocked: benefit evidence missing), pr-fy27, pr-q4fc, pr-hire | plan `projects` (W05, W01, W02, W06) | as is |
| SS sc-up (price +3%), sc-down (volume -8%) | presets Upside, Downside | see the presets below |
| SS rate_vintage EUR/USD 1.08 and 3-month rate 3.2% at 30 Sep 2026, diesel 1.62 | `fx_rate` Sep 2026, `external_series` EURIBOR3M_SYN, DIESEL_SYN | the rest of each path is synthetic |
| SS scn_quarter net debt about 25,000 | size of the term loan (40,000 k amortising 133.33 k a month = the seed's 400 a quarter) | |

### Qarnet Energy Group

| Seed fact | Where it lands | How |
|---|---|---|
| OG COMPANY, entities oe-ups/mid/dwn/mkt/cor (codes, names, segments) | `legal_entity` (ids kept); one business unit per entity (`ob-*`) | the seed's parent node `oe-grp` is represented by Qarnet Corporate, the legal parent |
| OG CC (cost centres and monthly opex budget per entity) | `cost_center` (`occ-<entity>-<cc>`), FY2026 budget opex | as is (x 1,000,000) |
| OG driver_paths (actual Jan 2025 - Oct 2026, budget 2026, forecast round 4) | `driver_actual` (each seed driver, plus engine volume/price), FY2026 budget drivers, forward drivers | verbatim values |
| OG gross(): revenue and cost of sales from production, Brent, discount, lifting cost, gas volume/tariff/processing cost, throughput/crack, marketing volume/margin, FX 3.6725 | `pl_actual` revenue and cogs, engine `volume`, `price`, `cogs_pct` | revenue = volume x price exactly (the seed rounded to 0.1 m; we keep the cents so bridges close) |
| OG opex_actual (incl. the refinery turnaround Apr/May 2026, upstream maintenance Jul 2026, corporate IT true-up Jun-Oct 2026, upstream operations +4% in 2026) | `pl_actual` personnel + other opex per cost centre | the seed's opex total per cost centre is kept exactly; personnel is carved out of it |
| OG DA per entity | `pl_actual` depreciation (exactly the seed's monthly amounts) | PPE is sized so the policy rate (7%) gives the same depreciation at the cutoff |
| OG CAPEX_B and og_capex formula | capex actuals (PPE roll-forward) and the forward capex plan | verbatim formula; Oct 2027 continues the index |
| OG og_policy: peg 3.6725, tax 9%, materiality 25 m, minimum cash 6,000 m | `fx_rate` (peg), plan `policies` | x 1,000,000 |
| OG og_cash: opening group cash 9,500 m (Jan 2026), April 2026 dividend 2,000 m | group cash at Dec 2025 = 9,500.00 m exactly; the April 2026 dividend | the opening is calibrated |
| OG og_fte (budget FTE, actual FTE 2026, cost per FTE, hires 6-9 a month) | `headcount_monthly` 2026, positions, workforce plan cost | see synthetic additions |
| OG og_commitment (8 open orders and contracts) | `po_line` (open, no receipt yet) | supplier names synthetic |
| OG og_plan27 (top-down / bottom-up EBITDA per entity, states) | FY2027 draft targets (`line: ebitda`) and submissions | challenged -> `returned`, in progress -> `in_progress` |
| OG og_round_item R5, og_ro risk oro-1 (OPEC+ quota), og_evidence oev-4 (turnaround overspend) | projects (R5 rolling forecast, Refinery turnaround 2027), Downside preset, the overspent budget code | |
| OG people ids (borrowed from Cedarline) | **not reused**: Qarnet has its own people (below) | the seat each person takes is in `people[].source` |

## Synthetic additions (everything the seeds lack)

Each item is labelled synthetic in the data (`(synthetic)` / `(fictional)` / `SYNTHETIC` in the row, or a
`source: synthetic` field in the JSON).

**Both companies**
- Chart of accounts with planning lines, balance-sheet accounts, cost-centre and journal numbering, `fiscal_period`
  status and close timestamps, `source_system` names.
- **Balance sheets** per entity and month that balance to the cent and roll forward: AR = revenue x DSO / days,
  inventory = cost of sales x DIO / days, AP = purchases x DPO / days (purchases = inventory change + cost of sales),
  PPE + capex - depreciation, accrued payroll + bonus accrual - bonus paid (paid each March), term-loan amortisation,
  revolver draws/repayments, other assets/liabilities held flat, equity + net profit - dividends. DSO/DIO/DPO per
  entity and month are in `driver_actual`.
- **Cash pool**: subsidiaries keep a fixed working balance and sweep the rest to the parent (Cedarline Group B.V.,
  Qarnet Corporate) every month; the position shows as `Intercompany cash pool receivable/payable` (other assets /
  other liabilities) and nets to zero for the group every month (plan `eliminations`). The opening position is the
  parent's funding of the subsidiaries. At each quarter end a subsidiary upstreams its quarter's profit to the parent,
  settled against the pool and booked in equity on both sides (no P&L effect, so the group P&L needs no elimination).
  External dividends are paid by the parent.
- Interest = opening term loan x rate / 12 + opening revolver x rate / 12; tax = max(0, monthly profit before tax) x
  tax rate per entity (no loss carry-forward).
- **Headcount** per department with opening + hires - exits + transfers in - transfers out = closing every month and
  the next month opening at the last closing; transfers come in pairs (group in = out). Personnel cost per department
  = payroll + benefits + bonus accrual and equals the ledger's personnel per unit and month.
- **Positions** (HR-restricted): one row per FTE; annual cost of filled positions = 12 x the department's October 2026
  payroll + benefits; vacancies and frozen positions; **one deliberate inconsistency per company** (spec M6
  "inconsistent HR positions"): Cedarline Retail/Stores has a leaver's position still `filled` (183 filled vs 182
  headcount); Qarnet Refining/Maintenance has 12 fixed-term turnaround positions still `filled` after the contracts
  ended in June 2026 (298 vs 286). Both rows carry an `INCONSISTENT (deliberate demo case)` note in `hr_core.position.hr_note`.
- **Commitments** for 2026: PR -> PO -> GR -> invoice chains, sized from the month's ledger cost so a posted invoice
  never exceeds what the ledger booked on its cost centre and account; budget codes per cost centre x account; and the
  M6 edge cases: a **duplicate invoice** (same vendor reference matched twice to one PO line), a **partial receipt**, a
  **goods-receipt reversal** (negative receipt pointing at the reversed one, then re-received), a **reversed invoice**
  (re-posted), a **cancelled PR**, an **invoice without a PO**, an **over-invoiced PO**; plus open PRs, approved PRs
  not yet converted, open orders, received-not-invoiced orders.
- **Treasury**: a term loan and a revolver at the parent; the revolver is undrawn at the cutoff (drawn in 2025,
  repaid), so the base plan never needs it and the Downside does.
- **External series**: CPI monthly for both (synthetic index, published the 10th of the next month), Brent monthly for
  Qarnet (the seed's path), Euribor and diesel for Cedarline; FX: EUR/USD month-end (synthetic path through the seed's
  1.08 at 30 Sep 2026) and the AED/USD peg.
- Fictional supplier and lender names (marked `(fictional)`).

**Cedarline only**
- Legal structure: Cedarline Group B.V. (NL, parent; Manufacturing and Shared services), Cedarline Distribution B.V.,
  Cedarline Retail N.V. (BE), Cedarline Services B.V.; nine cost centres.
- Cost lines the seed lacks, from SP unit_profile.cost minus the seed's lines (actual YTD Oct 2026, EUR k):
  Manufacturing other operating costs 180; Distribution subcontracted transport 4,200 (cogs) and warehouse rent and
  utilities 2,850; Retail goods for resale 12,600 (cogs) and store rent and utilities 1,400; Services parts 2,700 (cogs)
  and other costs 1,220. Their budgets are 1.5% below actual (under the 5% materiality, so only the seed's six
  variances are material) and their 2025 actuals 5% below 2026.
- Revenue drivers per entity: monthly volume (units, deliveries, baskets, service hours) and price with
  volume x price = revenue to the cent; 2025 and 2026 actual prices and FY2026 budget prices are synthetic, chosen so
  the price effect YTD is about -910 k (the seed's bridge step "Price -910"); Distribution's budget rate 502 is the
  seed's dr-rate-dist prior.
- PPE (8% a year, sample), depreciation, interest (term loan 4.2% = seed 3.2% + 1.0% margin; revolver 4.7%), tax 25%
  (sample assumption), dividends 1,000 k in May 2025, May 2026 and May 2027, group cash at the cutoff 21,750 k.
- 2025 headcount movements, departments (Production, Transport, Warehouse, Stores, Field service, Finance & HR),
  personnel split benefits 28% / bonus 4% of payroll.
- Synthetic people for roles the seed has no seat for: Femke de Jong (data_steward), Bram Visser (treasury), Elif
  Yilmaz (strategy_analyst), Joost Hermans (auditor).

**Qarnet only**
- Business units (one per entity), department mix per entity, 2025 FTE path into the seed's January 2026 level, hires
  scaled by entity size (the seed's 6-9 a month for Upstream), 12 fixed-term turnaround staff April-May 2026 (the
  seed's +12 FTE), personnel carved out of the seed's opex (benefits 22% / bonus 6% of payroll), 2025 pay 3% below 2026.
- Opening balance sheets, PPE sized from the seed's D&A at 7% (sample), interest from the facilities instead of the
  seed's flat 60 m (term loan 13,500 m at 5.25% amortising 50 m a month; revolver 2,500 m at 5.75%), quarterly
  dividends to the shareholder (2025: 6,000 / 6,500 / 6,500 / 6,500 m; 2026: 6,000 m Mar, the seed's 2,000 m Apr,
  5,000 m Jun, 5,500 m Sep; forward 6,500 / 7,000 / 7,000 / 7,000 m).
- Qarnet's own people (14, synthetic names): Hessa Al Mansoori (head_fpa, fpa_publisher), Khalid Al Suwaidi (cfo),
  Priya Raman (fpa_analyst), Omar Farouk (financial_controller, budget_owner Corporate), Saeed Al Ketbi (budget_owner,
  project_owner; Upstream), Mariam Al Hashemi (budget_owner; Midstream & Gas), Rashid Al Nuaimi (budget_owner,
  project_owner; Refining), Layla Mahmoud (budget_owner; Marketing & Trading), Aisha Al Zaabi (hr_partner), Faisal Al
  Marri (treasury), Arjun Menon (data_steward), Noura Al Dhaheri (strategy_analyst), Yousef Al Hammadi
  (investment_committee), Samira Qureshi (auditor).
- The round-4 forecast stops at Sep 2027; Oct 2027 repeats September.

## The plan fixtures (DESIGN section 4)

Each fixture has exactly the section-4 keys plus a few the engine and API need, all documented here:

- top level: `label`, `company_name`, `currency`, `amount_scale`, `forward_periods` (2026-11 ... 2027-10),
  `eliminations` (the cash-pool rule: `asset_account_id` / `liability_account_id` net to zero for the group);
- `policies`: section 4's keys plus `cash_floor_scope: group`, `treasury_entity_id` (the parent: borrower, cash-pool
  header, dividend payer), `dividend_entity_id`, `debt_rate_pct`, `auto_repay_facility`, `bonus_payment_month`,
  `net_debt_to_ebitda_max`, `units` (tax_rate and depreciation_rate_annual are **fractions**, `*_pct` are
  **percent**) and `sources`. Cedarline adds `headcount_cap_fte` 620 and `capex_envelope` 9,000,000 (seed
  policy_bound);
- `drivers[]`: `engine_input: true` for the engine's drivers, one per entity: `volume` + `price` (revenue = volume x
  price) or `revenue`, `cogs_pct` (percent of revenue), `other_opex` (currency a month, excluding personnel),
  `inflation_pct` (held at 0: the other-opex values are nominal plan values), `dso_days`, `dio_days`, `dpo_days`,
  `scheduled_repayment` (0 where an entity has no term debt). `engine_input: false` marks the seed's operational
  drivers shown on the Drivers tab (Brent, production, crack, diesel, pay increase, ...);
- `workforce_plan[]`: one row per department and forward month; the opening FTE is the warehouse's
  `headcount_monthly.closing_fte` at 2026-10;
- `budgets[]`: `FY2026-approved` (monthly lines by entity / unit / cost centre / account, and `budget_drivers`:
  budget volume and price per entity and month for the variance bridge); `FY2027-draft` (targets, submissions with
  `submitted_on`, `submitted_amount` and the `line` they are measured on, lines of the submitted units). Qarnet's
  FY2027 targets and submissions are EBITDA per entity (`line: ebitda`, a derived measure: revenue + cogs + personnel +
  other_opex) because that is what the seed holds; its draft has no lines yet;
- `capex_plan[]`: base capex with a `status` (approved / committed). Cedarline's distribution-centre automation phase 2
  is not in the base: it is the W05 project's `capex_request` until its gate passes;
- `scenario_presets[]`: Base (no deltas), Upside, Downside, deltas in DESIGN 5.2's shape (`driver_id`, `entity_id`
  or null = every entity with the driver, `period_from`, one of `pct_change` / `abs_change` / `new_value`, `reason`);
- `people[]` (`title`, `source` added), `projects[]` (`status`, `owner_email`, `entity_id`, `bu_id`, `fiscal_year`,
  `current_step`, `source` added).

### Expected outcomes (the generator's reference projection, `generate.project`)

A small re-implementation of DESIGN 5.1 checks the fixtures: entity P&L and working capital from the drivers, financing
at group level (the cash pool) with the revolver drawn to the floor and repaid above it. The module's engine is the real
calculation; these are the numbers it should land near, given **group-level** financing.

| | Cedarline (EUR) | Qarnet (AED) |
|---|---|---|
| Cash floor | 18,000,000 | 6,000,000,000 |
| Group cash at the cutoff | 21,750,000 | 11,423,800,845 |
| Base: lowest closing cash, Nov 2026 - Oct 2027 | 19,091,388 (no breach, revolver unused) | 7,809,247,680 (no breach, revolver unused) |
| Upside: lowest closing cash | 19,192,832 | 8,859,748,349 |
| Downside: lowest closing cash, first breach | 15,607,851, from 2027-03 (revolver 2,500,000 fully drawn) | 11,428,885, from 2027-06 (revolver 2,500,000,000 fully drawn) |
| Base EBITDA, 12 forward months | 10,846,601 | 35,905,326,852 |

Downside presets: Cedarline volume -8% from 2026-11 (seed sc-down), price -2% from 2027-01 (renewals, seed ev-3),
DSO +15 days; Qarnet upstream price -30% (Brent about 52 USD/bbl), upstream volume -5% (seed risk oro-1: OPEC+ quota),
upstream cogs_pct +5.5 points (lifting cost per barrel unchanged).

### Budget availability (FY2026 approved budget - 2026 actual - open orders - approved PRs)

| Company | Budget code | FY2026 budget | Actual Jan-Oct | Open | Available |
|---|---|---:|---:|---:|---:|
| Cedarline | BC-DIS-TRN-7200 Fuel and freight | 4,418,000 | 3,990,000 | 781,000 | **-353,000 (-8.0%, overspent)** |
| Cedarline | BC-RET-MKT-4500 Marketing | 1,718,000 | 1,510,000 | 140,000 | **68,000 (4.0%, near exhausted)** |
| Qarnet | BC-DWN-MNT-620000 Refining maintenance | 461,760,000 | 477,300,920 | 38,000,000 | **-53,540,920 (-11.6%, overspent: the 2026 turnaround)** |
| Qarnet | BC-COR-IT-620000 Corporate IT | 258,960,000 | 246,026,534 | 12,000,000 | **933,466 (0.4%, near exhausted: the licence true-up)** |

Qarnet's Upstream maintenance (1.9% left) and Upstream operations (2.6% left) are also near exhausted, because of the
seed's open orders (compressor overhaul 42.5 m, well services 96 m) on top of the seed's 2026 overspend.

### Spec M6 test cases covered by the data

| M6 case | Where |
|---|---|
| incomplete budget submission | Cedarline FY2027: Distribution `in_progress`, Shared services `not_started` (due 2026-11-08); Qarnet: Refining `returned`, Corporate `in_progress` (due 2026-11-10) |
| duplicate PO match | one duplicate invoice per company (same vendor reference and amount matched twice to one PO line) |
| cash-floor breached scenario | the Downside preset of each company (above) |
| missing benefits evidence, Distribution centre automation | Cedarline project W05, `status: blocked`, `blocked_reason` |
| inconsistent HR positions | one department per company, rows noted `INCONSISTENT (deliberate demo case)` |
| cross-tenant attempt | two tenants, separate databases, no shared person or email |
| model beats baseline / under-coverage, peers, gate reviews, overrides | not part of this data set (forecast models, peers and gates live in the FP&A store) |

## SQL checks

`generate.py --check` runs these against both databases (all PASS on the load of 12 Nov 2026; every query returns a
`failures` column, 0 = pass). Results of that run:

| Check | Cedarline | Qarnet |
|---|---|---|
| bs_balanced | PASS, 88 entity-months | PASS, 110 entity-months |
| bs_assets_eq_liabilities_equity | PASS, 88 | PASS, 110 |
| equity_moves_by_profit_and_dividends | PASS, 2 dividend months, 2,000,000 | PASS, 8 dividend months, 44,000,000,000 |
| cash_explained_by_cfo_cfi_cff | PASS, 21 months: CFO 13,120,050, CFI -7,471,635, CFF -6,800,000 | PASS, 21 months: CFO 55,608,990,310, CFI -9,543,400,000, CFF -46,550,000,000 |
| working_capital_days | PASS, 88 | PASS, 110 |
| revenue_eq_volume_x_price | PASS, 88 | PASS, 88 |
| headcount_rollforward | PASS, 132 department-months | PASS, 462 |
| personnel_gl_eq_hr | PASS, 110 unit-months | PASS, 110 |
| intercompany_nets_to_zero | PASS, 22 months | PASS, 22 months |
| commitment_edge_cases | PASS (dup 1, partial 6, GR reversal 1, reversed invoice 1, cancelled PR 1, no-PO 1, over-invoiced 2) | PASS (1, 1, 1, 1, 1, 1, 2) |
| invoices_within_ledger | PASS, 55 cells | PASS, 67 cells |
| periods_and_cutoff | PASS, 22 closed to 2026-10, 1 open | PASS |
| positions_vs_headcount | PASS, exactly the deliberate case | PASS, exactly the deliberate case |
| commitments_by_budget_code | information | information |

Every binding CTE executes in its database with all contract columns (`WITH <binding> SELECT <columns> FROM <entity>`,
19 entities each; the row counts equal the table counts above).

1. **bs_balanced** — debits = credits for every entity and month.

```sql
SELECT count(*) AS entity_months, count(*) FILTER (WHERE s <> 0) AS failures
  FROM (SELECT period_key, le_id, sum(closing_dc) AS s FROM erp_gl.balance_snapshot GROUP BY 1, 2) x;
```

2. **bs_assets_eq_liabilities_equity** — assets = liabilities + equity (contract lines) for every entity and month.

```sql
SELECT count(*) AS entity_months, count(*) FILTER (WHERE assets <> liab_eq) AS failures
  FROM (SELECT b.period_key, b.le_id,
               sum(b.closing_dc) FILTER (WHERE a.fpa_line IN ('cash', 'ar', 'inventory', 'ppe', 'other_assets')) AS assets,
               sum(-b.closing_dc) FILTER (WHERE a.fpa_line NOT IN ('cash', 'ar', 'inventory', 'ppe', 'other_assets')) AS liab_eq
          FROM erp_gl.balance_snapshot b JOIN erp_master.gl_account a USING (acct_id) GROUP BY 1, 2) x;
```

3. **equity_moves_by_profit_and_dividends** — group equity changes by net profit less dividends only.

```sql
WITH eq AS (SELECT b.period_key AS p, sum(-b.closing_dc) AS eq FROM erp_gl.balance_snapshot b
              JOIN erp_master.gl_account a USING (acct_id) WHERE a.fpa_line = 'equity' GROUP BY 1),
     np AS (SELECT period_key AS p, sum(-amount_dc) AS np FROM erp_gl.journal_line GROUP BY 1),
     mv AS (SELECT p, eq - lag(eq) OVER (ORDER BY p) - np AS r FROM eq JOIN np USING (p))
SELECT count(*) FILTER (WHERE r < 0) AS dividend_months, -sum(r) FILTER (WHERE r < 0) AS dividends_paid,
       count(*) FILTER (WHERE r > 0) AS failures FROM mv;
```

4. **cash_explained_by_cfo_cfi_cff** — group cash change = operating + investing + financing flows; cash pool nets out.

```sql
WITH bs AS (SELECT b.period_key AS p, a.fpa_line AS line,
                   sum(CASE a.normal_side WHEN 'D' THEN b.closing_dc ELSE -b.closing_dc END) AS bal
              FROM erp_gl.balance_snapshot b JOIN erp_master.gl_account a USING (acct_id) GROUP BY 1, 2),
     d AS (SELECT p, line, bal - lag(bal) OVER (PARTITION BY line ORDER BY p) AS chg FROM bs),
     w AS (SELECT p, sum(chg) FILTER (WHERE line = 'cash') AS cash, sum(chg) FILTER (WHERE line = 'ar') AS ar,
                  sum(chg) FILTER (WHERE line = 'inventory') AS inv, sum(chg) FILTER (WHERE line = 'ppe') AS ppe,
                  sum(chg) FILTER (WHERE line = 'other_assets') AS oth_a, sum(chg) FILTER (WHERE line = 'ap') AS ap,
                  sum(chg) FILTER (WHERE line = 'accrued_payroll') AS acc, sum(chg) FILTER (WHERE line = 'debt') AS debt,
                  sum(chg) FILTER (WHERE line = 'facility') AS fac, sum(chg) FILTER (WHERE line = 'other_liabilities') AS oth_l,
                  sum(chg) FILTER (WHERE line = 'equity') AS eq
             FROM d GROUP BY 1),
     pl AS (SELECT j.period_key AS p, sum(-j.amount_dc) AS np,
                   sum(j.amount_dc) FILTER (WHERE a.fpa_line = 'depreciation') AS da
              FROM erp_gl.journal_line j JOIN erp_master.gl_account a USING (acct_id) GROUP BY 1),
     cf AS (SELECT w.p, w.cash, pl.np + pl.da - w.ar - w.inv + w.ap + w.acc AS cfo, -(w.ppe + pl.da) AS cfi,
                   w.debt + w.fac + (w.eq - pl.np) AS cff, w.oth_l - w.oth_a AS pool
              FROM w JOIN pl USING (p) WHERE w.cash IS NOT NULL)
SELECT count(*) AS months, round(sum(cfo)) AS cfo, round(sum(cfi)) AS cfi, round(sum(cff)) AS cff, round(sum(cash)) AS cash_change,
       count(*) FILTER (WHERE cash <> cfo + cfi + cff + pool OR pool <> 0) AS failures FROM cf;
```

5. **working_capital_days** — AR, inventory and AP equal revenue x DSO, cost of sales x DIO, purchases x DPO over the month's days (driver_actual).

```sql
WITH pl AS (SELECT j.period_key AS p, j.le_id AS e, sum(-j.amount_dc) FILTER (WHERE a.fpa_line = 'revenue') AS rev,
                   sum(j.amount_dc) FILTER (WHERE a.fpa_line = 'cogs') AS cogs
              FROM erp_gl.journal_line j JOIN erp_master.gl_account a USING (acct_id) GROUP BY 1, 2),
     bs AS (SELECT b.period_key AS p, b.le_id AS e, sum(b.closing_dc) FILTER (WHERE a.fpa_line = 'ar') AS ar,
                   sum(b.closing_dc) FILTER (WHERE a.fpa_line = 'inventory') AS inv,
                   sum(-b.closing_dc) FILTER (WHERE a.fpa_line = 'ap') AS ap
              FROM erp_gl.balance_snapshot b JOIN erp_master.gl_account a USING (acct_id) GROUP BY 1, 2),
     dr AS (SELECT period_key AS p, le_id AS e, max(value) FILTER (WHERE driver_code = 'dso_days') AS dso,
                   max(value) FILTER (WHERE driver_code = 'dio_days') AS dio, max(value) FILTER (WHERE driver_code = 'dpo_days') AS dpo
              FROM ops.driver_actual GROUP BY 1, 2),
     x AS (SELECT bs.*, coalesce(pl.rev, 0) AS rev, coalesce(pl.cogs, 0) AS cogs, dr.dso, dr.dio, dr.dpo,
                  lag(bs.inv) OVER (PARTITION BY bs.e ORDER BY bs.p) AS inv_prev,
                  extract(day FROM to_date(bs.p, 'YYYY-MM') + interval '1 month - 1 day') AS dd
             FROM bs JOIN dr USING (p, e) LEFT JOIN pl USING (p, e))
SELECT count(*) AS entity_months,
       count(*) FILTER (WHERE abs(ar - round(rev * dso / dd, 2)) > 0.01 OR abs(inv - round(cogs * dio / dd, 2)) > 0.01
                          OR (inv_prev IS NOT NULL AND abs(ap - round((inv - inv_prev + cogs) * dpo / dd, 2)) > 0.01)) AS failures
  FROM x;
```

6. **revenue_eq_volume_x_price** — revenue = volume x price to the cent for every entity and month.

```sql
WITH pl AS (SELECT j.period_key AS p, j.le_id AS e, sum(-j.amount_dc) AS rev FROM erp_gl.journal_line j
              JOIN erp_master.gl_account a USING (acct_id) WHERE a.fpa_line = 'revenue' GROUP BY 1, 2),
     dr AS (SELECT period_key AS p, le_id AS e, max(value) FILTER (WHERE driver_code = 'volume') AS vol,
                   max(value) FILTER (WHERE driver_code = 'price') AS price FROM ops.driver_actual GROUP BY 1, 2)
SELECT count(*) AS entity_months, count(*) FILTER (WHERE round(vol * price, 2) IS DISTINCT FROM rev) AS failures
  FROM pl LEFT JOIN dr USING (p, e);
```

7. **headcount_rollforward** — opening + hires - exits + transfers in - out = closing; next opening = closing; group transfers in = out.

```sql
WITH h AS (SELECT *, lag(fte_closing) OVER (PARTITION BY le_id, bu_id, department ORDER BY period_key) AS prev_close
             FROM hr_core.headcount_monthly),
     t AS (SELECT period_key, sum(transfers_in) - sum(transfers_out) AS net FROM hr_core.headcount_monthly GROUP BY 1)
SELECT (SELECT count(*) FROM h) AS dept_months,
       (SELECT count(*) FROM h WHERE fte_opening + hires - exits + transfers_in - transfers_out <> fte_closing)
     + (SELECT count(*) FROM h WHERE prev_close IS NOT NULL AND prev_close <> fte_opening)
     + (SELECT count(*) FROM t WHERE net <> 0) AS failures;
```

8. **personnel_gl_eq_hr** — personnel in the ledger = payroll + benefits + bonus accrual in HR, per unit and month.

```sql
WITH gl AS (SELECT j.period_key AS p, j.bu_id, sum(j.amount_dc) AS cost FROM erp_gl.journal_line j
              JOIN erp_master.gl_account a USING (acct_id) WHERE a.fpa_line = 'personnel' GROUP BY 1, 2),
     hr AS (SELECT period_key AS p, bu_id, sum(payroll_cost + benefits_cost + bonus_accrual) AS cost
              FROM hr_core.headcount_monthly GROUP BY 1, 2)
SELECT count(*) AS unit_months, count(*) FILTER (WHERE gl.cost IS DISTINCT FROM hr.cost) AS failures
  FROM gl FULL JOIN hr USING (p, bu_id);
```

9. **intercompany_nets_to_zero** — cash-pool receivables = payables every month (the elimination rule).

```sql
SELECT count(*) AS months, count(*) FILTER (WHERE s <> 0) AS failures
  FROM (SELECT b.period_key, sum(b.closing_dc) AS s FROM erp_gl.balance_snapshot b JOIN erp_master.gl_account a USING (acct_id)
         WHERE a.acct_name LIKE 'Intercompany%' GROUP BY 1) x;
```

10. **commitment_edge_cases** — each M6 edge case is present at least once.

```sql
SELECT *, (duplicate_invoice = 0)::int + (partial_receipt = 0)::int + (gr_reversal = 0)::int + (reversed_invoice = 0)::int
        + (cancelled_pr = 0)::int + (invoice_without_po = 0)::int + (over_invoiced_po = 0)::int AS failures
  FROM (SELECT (SELECT count(*) FROM (SELECT 1 FROM erp_ap.invoice WHERE inv_status = 'POSTED' AND po_no IS NOT NULL
                                       GROUP BY vendor_ref, po_no, po_item, inv_value HAVING count(*) > 1) d) AS duplicate_invoice,
               (SELECT count(*) FROM erp_proc.purchase_order WHERE po_status = 'PART') AS partial_receipt,
               (SELECT count(*) FROM erp_proc.goods_receipt WHERE reversed_gr_doc IS NOT NULL) AS gr_reversal,
               (SELECT count(*) FROM erp_ap.invoice WHERE inv_status = 'REVERSED') AS reversed_invoice,
               (SELECT count(*) FROM erp_proc.purchase_requisition WHERE pr_status = 'CNL') AS cancelled_pr,
               (SELECT count(*) FROM erp_ap.invoice WHERE po_no IS NULL) AS invoice_without_po,
               (SELECT count(*) FROM (SELECT 1 FROM erp_proc.purchase_order o JOIN erp_ap.invoice i USING (po_no, po_item)
                                       WHERE i.inv_status = 'POSTED' GROUP BY o.po_no, o.po_item, o.net_value
                                      HAVING sum(i.inv_value) > o.net_value) x) AS over_invoiced_po) c;
```

11. **invoices_within_ledger** — posted order invoices never exceed the ledger cost of their cost centre, account and month.

```sql
WITH inv AS (SELECT to_char(i.inv_date, 'YYYY-MM') AS p, c.cc_id, c.acct_id, sum(i.inv_value) AS inv
               FROM erp_ap.invoice i JOIN erp_proc.purchase_order o USING (po_no, po_item)
               JOIN erp_master.budget_code c ON c.budget_code = o.budget_code
              WHERE i.inv_status = 'POSTED' GROUP BY 1, 2, 3),
     gl AS (SELECT period_key AS p, cc_id, acct_id, sum(amount_dc) AS cost FROM erp_gl.journal_line GROUP BY 1, 2, 3)
SELECT count(*) AS cells, count(*) FILTER (WHERE gl.cost IS NULL OR inv.inv > gl.cost) AS failures
  FROM inv LEFT JOIN gl USING (p, cc_id, acct_id);
```

12. **periods_and_cutoff** — 22 closed periods to 2026-10, 2026-11 open, no actual rows after the cutoff.

```sql
SELECT count(*) FILTER (WHERE period_status = 'C') AS closed, max(period_key) FILTER (WHERE period_status = 'C') AS last_closed,
       count(*) FILTER (WHERE period_status = 'O') AS open_periods,
       (count(*) FILTER (WHERE period_status = 'C') <> 22)::int + (count(*) FILTER (WHERE period_status = 'O') <> 1)::int
     + ((SELECT count(*) FROM erp_gl.journal_line WHERE period_key > '2026-10')
      + (SELECT count(*) FROM erp_gl.balance_snapshot WHERE period_key > '2026-10')
      + (SELECT count(*) FROM hr_core.headcount_monthly WHERE period_key > '2026-10')
      + (SELECT count(*) FROM ops.driver_actual WHERE period_key > '2026-10') > 0)::int AS failures
  FROM erp_master.fiscal_period;
```

13. **positions_vs_headcount** — exactly one deliberate inconsistency: filled positions differ from headcount in one department.

```sql
WITH pos AS (SELECT bu_id, department, sum(fte) AS filled FROM hr_core.position WHERE pos_status = 'FILLED' GROUP BY 1, 2),
     hc AS (SELECT bu_id, department, fte_closing FROM hr_core.headcount_monthly WHERE period_key = '2026-10')
SELECT string_agg(bu_id || '/' || department || ': positions ' || filled || ' vs headcount ' || fte_closing, '; ') AS mismatch,
       abs(count(*) - 1) AS failures
  FROM pos JOIN hc USING (bu_id, department) WHERE filled <> fte_closing;
```

14. **commitments_by_budget_code** — information: 2026 actual, open orders and approved requisitions per budget code (availability = FY2026 budget from the plan fixture - these).

```sql
WITH a AS (SELECT c.budget_code, sum(j.amount_dc) AS actual_2026 FROM erp_master.budget_code c
             JOIN erp_gl.journal_line j ON j.cc_id = c.cc_id AND j.acct_id = c.acct_id AND j.period_key BETWEEN '2026-01' AND '2026-10'
            GROUP BY 1),
     i AS (SELECT po_no, po_item, sum(inv_value) AS inv FROM erp_ap.invoice WHERE inv_status = 'POSTED' GROUP BY 1, 2),
     o AS (SELECT o.budget_code, sum(greatest(0, o.net_value - coalesce(i.inv, 0))) AS open_orders
             FROM erp_proc.purchase_order o LEFT JOIN i USING (po_no, po_item) WHERE o.po_status <> 'CANC' GROUP BY 1),
     r AS (SELECT budget_code, sum(value_lc) AS approved_prs FROM erp_proc.purchase_requisition WHERE pr_status = 'APP' GROUP BY 1)
SELECT string_agg(budget_code || ' ' || actual_2026 || ' / ' || coalesce(open_orders, 0) || ' / ' || coalesce(approved_prs, 0),
                  '; ' ORDER BY budget_code) AS actual_open_reserved, 0 AS failures
  FROM a LEFT JOIN o USING (budget_code) LEFT JOIN r USING (budget_code);
```

## Points for the engine and API builders

- **Financing is group-level.** The cash floor, the revolver and the dividends belong to the group (the parent is the
  cash-pool header, the borrower and the payer: `policies.treasury_entity_id`). Per entity, the subsidiaries keep a
  small working balance; applying the group floor to each entity would report false breaches.
- **Eliminations**: the only intercompany balances are the cash-pool receivable/payable (plan `eliminations`); upstream
  dividends are booked in equity on both sides, so the group P&L needs no elimination and group equity is the sum.
- **Opening balances** for the forward plan are the warehouse's `bs_balance` at 2026-10 (they balance per entity) and
  `headcount_monthly.closing_fte` at 2026-10; the plan fixture does not repeat them.
- **Units**: amounts in currency units; `tax_rate` and `depreciation_rate_annual` are fractions; every `*_pct` is a
  percentage; `cogs_pct` is a percentage of revenue; `other_opex` excludes personnel (the workforce plan drives it).
- **Qarnet FY2027** targets and submissions are EBITDA (`line: ebitda`), not a canonical P&L line.
