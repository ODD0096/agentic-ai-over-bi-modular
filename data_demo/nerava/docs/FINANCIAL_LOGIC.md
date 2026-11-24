# Financial logic (NEG-DEMO) — rules, conventions and the SQL that proves them

Every rule below is enforced on the canonical layer by a reconciliation query in `sql/recon/` (a violation query
passes when it returns no rows) and run by `validate` and the tests. Tolerances are stated where rounding applies.

## Conventions

- **Sign**: GL and plan amounts are signed — debit +, credit −. Management presentation: EBITDA contribution of a line
  = −signed USD amount (income +, cost −). Revenue GL lines are therefore negative; staff cost positive.
- **Currencies**: each GL line carries transaction currency/amount, functional currency/amount and USD (group) amount
  plus the USD rate used (`fx_rate_usd`, rate type `M` = market daily mid from SRC-MKT). Plan lines carry the plan
  currency, the version's planning rate (from its price deck) and USD/functional amounts.
- **Dated FX rule**: the rate for posting date d is the market rate of d, else the latest published rate up to 3 days
  before d (weekends). Pegged currencies use the peg (AED 3.6725, OMR 0.3845, QAR 3.64 per USD).
- **Document balancing**: each document balances in the transaction currency; its balance-sheet line absorbs
  translation rounding, so documents also balance exactly in functional currency and USD.
- **Rounding**: half away from zero (matches SQL `ROUND`). Volumes are integers (BBL, MSCF, MMBTU).

## §1 Production: gross, WI, net, liftings, sales (R05)
`net_entitlement = round(gross × WI(asset, date))`, WI effective-dated per asset (`dim_asset_interest`). Royalty /
PSA entitlement mechanics are **not modelled** (entitlement = WI share). Net ≠ liftings ≠ sales by construction:
liftings follow a monthly lift-to-heel programme (parcels, end-of-month heel per field), crude sales are invoiced per
lifting, gas is sold monthly after 3% shrinkage at 1.05 MMBTU/MSCF. Checks: net = round(gross × WI) for every day;
COMM terminal `production_in` = historian net oil; JV monthly allocation = sum of daily gross; well sum = field gross.

## §2 Inventory (R06)
`closing = opening + eligible production + receipts − liftings − losses` per location (field terminal, refinery crude
tank, product tank), product and day; `opening(d) = closing(d−1)`; no negative stock; terminal liftings = lifting
records. Losses: 0.15% of net oil at terminals, 0.05% refinery crude tank, 0.04% product tanks.

## §3 Revenue (R07)
Revenue = invoiced sold volume × realised unit price **at transaction (invoice) level**: `amount = round(qty × price, 2)`.
Crude: realised price = benchmark (Brent mean of 5 trading days around the B/L date) + OSP differential (grade,
month; SRC-MKT realised price adjustments) + contract premium; invoice currency USD. Every sales invoice reaches the
GL revenue account (doc reference = invoice number) at the same USD amount; crude invoice quantity = B/L quantity.

## §4 GL integrity, management P&L and EBITDA (R01, R03, R04)
Accounts map to management lines (`dim_account.mgmt_line`); `dim_mgmt_line.ebitda` flags EBITDA lines (all revenue,
COGS, opex, staff, G&A, incident, exploration, unallocated); DD&A and net finance cost (interest, IC dividend income)
are below EBITDA. EBITDA by entity/segment: `sql/metrics/ebitda.sql`. Roll-up entity → segment → group is checked.

## §5 TB vs GL (R02)
ERP `tb_balances` (period movements per company code/period/account, functional + USD, line counts) equals the
aggregation of `bseg` exactly. No balancing entries are invented; a difference would be a failure.

## §6 Commitments and actuals — consumption policy (R09)
GL actual is recognised **at goods/service receipt** (doc type WE: Dr expense or AUC, Cr GR/IR). A PO-based vendor
invoice clears GR/IR (Dr GR/IR, Cr AP) and never hits P&L/AUC again; direct (non-PO) invoices are the actual and
carry no commitment. Open commitment of a PO line = net value − GR value, and 0 once flagged final delivery.
Hence for every open line: GR + open commitment = PO value; no double counting. PROC's own snapshot must agree.

## §7 AFE budget, remaining and EAC (R10, metric PROJECT_EAC)
`approved_AFE = baseline + Σ approved change orders`; `remaining = approved − posted actuals − open commitments`.
Actuals per AFE = GL lines on the AFE's WBS (incl. the horizon-opening AUC balance); CAPEX's cost_actuals must equal
them; CAPEX commitments = PROC open commitments on the WBS (EUR contracts at the AFE planning rate 1.12 USD/EUR).
EAC versions are monthly (`fact_afe_eac`); flags: consumption ≥ 90% of approved; overrun risk when latest EAC >
approved. EAC sensitivity is visible as the series of EAC versions (and the incremental EAC revision of the JV AFE).

## §8 JV (R11, metric JV_EXPOSURE)
Billed share = round(gross × WI applied by the operator) (±1 cent). Expected share uses NEG's effective-dated WI;
differences must be covered by an open dispute (±0.25 for per-line cent rounding). Fixture: JV-QAT billed at 30% for
Jul–Oct 2026 while NEG's WI is 32.5% from 2026-07-01 → difference = dispute DSP-QJV-2026-01. NEG's GL JIB postings per
JV-period equal the operator's billing. Cash calls are advances (130100) settled against the JIB.

## §9 Versions: actuals vs forecasts vs targets (R12)
Actuals live only in the GL; budgets, latest estimates (LE, with a cutover period), targets, strategic plans and decks
live in plan/deck tables. The version register (`reg_dataset_version`) records status, lock flag and a content
checksum; the canonical layer recomputes it — a locked (official) version whose content changed fails. Closed
periods have locked close versions (`reg_close_version`, checksum over GL aggregates by entity/account/cc/pc).
Working versions (`*-WRK`) are labelled "working (not official)". Synthetic forecast rows are generated by perturbing
plan/actual values — this is **not** a forecasting model.

## §10 Group totals and eliminations (R14, R16)
Policy (company.yaml): full consolidation at 100%; IC revenue and cost are eliminated only for matched pairs
(partner company code + period); unmatched differences stay visible as close reconciliation items (fixture: the
NEG-006 → NEG-016 October management fee booked by the receiver on 2026-11-03). Unrealised profit in IC inventory is
not eliminated. IC invoices are cash-settled 20 days after the seller's posting. Statutory IFRS, tax and GL posting are
out of scope. Quarterly IC dividends move subsidiary cash above USD 50m to NEG-001, which distributes the same amount
to its fictional shareholders (below EBITDA; historical records only).

## §11 EBITDA driver decomposition (fixture A) — `sql/metrics/ebitda_bridge.sql`
Scope: entities of segment SEG-UP; period 2026-10; budget = `BUD-2026`; budget FX = planning rates of deck `BUD26`.
For each EBITDA line, contribution c = −USD; c_br = −round(transaction amount × budget rate, 2).

- Revenue lines (REV_OIL, REV_GAS) grouped by (profit centre = field, product):
  `P_b = budget revenue / budget quantity`, `V_b` budget quantity, `R_a` actual revenue at budget FX, `V_a` invoiced quantity.
  **Price** = Σ (R_a − P_b × V_a) **Volume/downtime** = Σ (V_a − V_b) × P_b (a group without budget is all volume).
- **Lifting/intervention** = Σ c_br(actual) − Σ c(budget) over bridge category LIFT_INTERV (lifting, intervention, maintenance, JV operated costs).
- **FX** = Σ (c − c_br) over all actual EBITDA lines (actual dated rates vs budget rates).
- **Other** = Σ c_br(actual) − Σ c(budget) over the remaining EBITDA lines (staff, G&A, transport, marketing, incident, exploration …).
Identity: Price + Volume + Lifting/intervention + FX + Other = actual EBITDA − budget EBITDA (residual < USD 1).
A Python twin (`analytics/bridge.py`) computes the same from canonical rows; the test requires agreement within USD 5.

## §12 How fixture A is produced (generator calibration, `world/build.py`)
The generator solves five natural records so that the decomposition — computed later from the data — lands on the
targets; nothing stores bridge numbers: (1) a BUD-2026 central G&A allocation line at NEG-002 (budget = 468.000m),
(2) FLD-OMN-A's end-October terminal heel (one larger lifting: volume −44), (3) the ALPHA-BLEND October OSP
differential in SRC-MKT (price +26), (4) a GBP subsea riser repair receipt at NEG-003 (FX −3: GBP budget 1.21 vs dated
1.37), (5) a USD intervention receipt on the expensed fixture AFE (lifting/intervention −11) and an AED incident-
response receipt (other −5). Values per profile are written to `generator_manifest.json` (`calibration`).
Documented tolerance: each component within USD 1,000 of target (unit prices have 4 decimals); observed ≤ USD 25.

## §13 Payroll (R08) and currency/unit presence (R13), documents (R15)
HR actual payroll (latest drop per period) equals GL staff cost per entity, cost centre and period in functional
currency. Every canonical money column has a currency column and every volume a unit (R13). Document files match their
registered sha256 and every GL→document link resolves (R15).

## Metrics (catalog as data: `config/metrics.yaml`, loaded as `canon.dim_kpi`)
EBITDA, REVENUE, GROSS_MARGIN, OCF (indirect: EBITDA − Δ operating working capital; cash tax out of scope), CAPEX
(AUC additions), FCF (OCF − capex paid), BUDGET_VS_ACTUAL, COST_PER_BOE, PRODUCTION_BOED, UPTIME, FTE, JV_EXPOSURE,
PROJECT_EAC (90% flag), FORECAST_ACCURACY (MAPE of LE versions on closed forecast months), REFORECAST_TRIGGER (days
where |Brent − LE deck| > USD 5; triggered at 20 consecutive trading days). Run: `cli metrics --period 2026-10`.
