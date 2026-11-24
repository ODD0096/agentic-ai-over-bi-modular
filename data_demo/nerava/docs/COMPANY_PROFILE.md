# Nerava Energy Group (NEG) — company profile (SYNTHETIC DEMO)

Nerava Energy Group is a **fully fictional** integrated oil and gas company used as the data foundation for a future
"Frontier Finance Budgeting & FP&A V3". Namespace: `NEG-DEMO`. Every name, field, partner, supplier, customer,
position and figure is generated; nothing represents a real company, person, asset, place-specific facility or
identifier. Configuration: `config/company.yaml` (single source for everything below).

> The functional reference ("Northstar FP&A" V3 transcription) is **not available as a file in this repository**.
> This build proceeds from the written brief only. Its relevant points (personas, D1–D5, W3, W4, W5, W8, W9 and the
> O&G pack) are covered as data, as listed in FIXTURES_AND_EXPECTED_RESULTS.md. No screen, workflow or agent uses the data.

## Group structure

Reporting currency **USD**; fiscal year = calendar year, monthly periods. 16 legal entities in 5 countries and 4 segments.

| Entity | Name | Country | Functional ccy | Segment | Role |
|---|---|---|---|---|---|
| NEG-001 | Nerava Energy Holdings | AE | AED | Corporate | parent / corporate |
| NEG-002 | Nerava UAE Upstream | AE | AED | Upstream | operated upstream (FLD-UAE-A) + non-operated FLD-UAE-JV |
| NEG-003 | Nerava Offshore Operations | AE | AED | Upstream | offshore operated upstream (FLD-UAE-B) |
| NEG-004 | Nerava UAE Midstream | AE | AED | Midstream | gas processing plant AE-1 |
| NEG-005 | Nerava Energy Trading | AE | USD | Downstream | marketing / trading (marketing fees) |
| NEG-006 | Nerava Corporate Services | AE | AED | Corporate | shared services (management fees) |
| NEG-007 | Nerava Oman Exploration | OM | OMR | Upstream | exploration |
| NEG-008 | Nerava Oman Production | OM | OMR | Upstream | operated upstream (FLD-OMN-A) |
| NEG-009 | Nerava Oman Pipeline | OM | OMR | Midstream | 1,020 km crude trunkline |
| NEG-010 | Nerava Qatar JV Investments | QA | USD | Upstream | non-operated JV (FLD-QAT-JV) |
| NEG-011 | Nerava Qatar Gas | QA | QAR | Midstream | gas interest / tolling |
| NEG-012 | Nerava UK Treasury | GB | USD | Corporate | treasury planning only (no payments) — holds group borrowings |
| NEG-013 | Nerava UK Energy Services | GB | GBP | Corporate | oilfield services (IC services to NEG-003) |
| NEG-014 | Nerava UK Projects | GB | GBP | Corporate | project services |
| NEG-015 | Nerava Netherlands Refining | NL | EUR | Downstream | refinery NL-1 (160 kbbl/d nameplate) |
| NEG-016 | Nerava Netherlands Marketing | NL | EUR | Downstream | refined-products distribution |

USD functional currency is used where the primary economic environment is USD (NEG-005 trades and settles crude in
USD; NEG-010's operator billing, cash calls and liftings are USD; NEG-012 holds USD borrowings) — the rationale is
stored per entity (`dim_entity.fx_rationale`). AED, OMR and QAR are pegged to USD (3.6725, 0.3845, 3.64).

**Ownership (equity, effective-dated)** is kept separate from **asset working interests**: NEG-001 owns most entities
100%; NEG-008 is 70% owned (fictional minority holder OM-1); NEG-009 is owned by NEG-008 60% until 2025-06-30 and
75% from 2025-07-01; NEG-014 by NEG-013; NEG-016 by NEG-015. Management hierarchy: Group → segment → region
(segment × country) → entity. Consolidation policy (management view only): controlled entities at 100%; minority
interests not deducted from EBITDA; only matched intercompany pairs are eliminated; unrealised profit in IC
inventory is not eliminated (documented simplification). Statutory IFRS consolidation and tax are out of scope.

## Operating footprint

| Field | Holder | Operated | Gross capacity (2026) | WI (effective-dated) | Grade |
|---|---|---|---|---|---|
| FLD-UAE-A | NEG-002 | yes | 84 kbbl/d oil + 36 mmscf/d gas (≈90 kboe/d) | 100% | ALPHA-BLEND |
| FLD-UAE-B | NEG-003 | yes (offshore) | 61 kbbl/d + 24 mmscf/d (≈65 kboe/d) | 100% | BRAVO-OFFSHORE |
| FLD-OMN-A | NEG-008 | yes | 70 kbbl/d + 30 mmscf/d (≈75 kboe/d) | 70% | OMAN-C |
| FLD-QAT-JV | NEG-010 | no (Operator Q) | 50 kbbl/d + 180 mmscf/d (≈80 kboe/d) | 30% → **32.5% from 2026-07-01** | QJV-CONDENSATE |
| FLD-UAE-JV | NEG-002 | no (Operator U) | 100 kbbl/d + 60 mmscf/d (≈110 kboe/d) | 30% | UJV-LIGHT |

Capacities decline 3–6% a year by date; daily availability varies; planned and unplanned outages are listed in
`company.yaml` (incl. the fixture-A shutdown of FLD-UAE-B, 2026-10-07..15 at 0% and 10-16 at 50%).
Gross, WI, net entitlement, losses (0.15%), terminal stock and liftings are separate quantities; net never equals the
sum of gross. Gas is sold monthly (shrinkage 3%, 1.05 MMBTU/MSCF) — UAE gas to NEG-004 (IC), others to fictional buyers.

Midstream: gas plant AE-1 (inlet = gross gas of UAE-A + UAE-B, NGL 30 bbl/mmscf, residue gas, partner tolling);
Oman trunkline (1,020 km, USD 1.10/bbl tariff, four shippers incl. NEG-008 IC, monthly nominations).
Downstream: refinery NL-1 (160 kbbl/d, ~87% utilisation, yields gasoline 30% / diesel 34% / jet 11% / fuel oil 12% /
naphtha 8%, turnarounds 2025 CDU, 2026 FCC partial, 2027 HDS planned), crude tank and product tanks, product sales
(40% IC to NEG-016), one IC crude parcel per month from FLD-UAE-A.

Commercial: liftings (lift-to-heel monthly programme, parcels 250–500 kbbl), contracts per field and buyer, cargo
invoices priced at Brent 5-trading-day window + OSP differential + contract premium, gas/NGL/tariff/tolling/product invoices.

## Projects, people, reference data

- AFEs: ~150 in demo (40 tiny, ~600 load): drilling, well intervention, pipeline, refining, sustaining, expansion,
  exploration; baseline, change orders, phasing, actuals through PO receipts, open commitments, monthly EAC versions,
  milestones, carryover candidates and separate approved allocations. Five fixture AFEs are always present.
- People: 3,000 synthetic positions (grade, cost centre, FTE, filled/vacant history) — **no names or personal
  identifiers**; payroll only as cost-centre aggregates (plan and actual).
- Personas (reference only, no login): CFO, FP&A Manager, FP&A Analyst, Financial Controller, Budget Owner, BU Head,
  Platform Administrator, Internal Audit — linked to synthetic positions; every cost centre has a budget-owner position.
- DoA thresholds (budget transfers, AFE approvals, management adjustments) and materiality thresholds are reference
  tables; approvals in the data are historical records only.
- Master tables: entities, ownership, hierarchy, segments, BUs, fiscal periods, CoA (58 accounts) with management lines,
  cost centres (50), profit centres (24), products (8), units (10) with conversions, assets, wells, suppliers (128),
  customers (43 incl. IC), JV partners, positions, AFEs/projects, currencies, KPIs, price decks, scenarios.
