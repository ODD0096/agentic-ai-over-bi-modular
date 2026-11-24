SYNTHETIC DEMO DOCUMENT — fictional bank (Sahra Gulf Bank). Not a real methodology; for a governed retrieval demo only.

# IFRS 9 Expected Credit Loss Methodology — RP-ECL-01

Document id: SGB-RP-ECL-01. Owner: Head of Credit Risk Analytics. Approved by: Chief Risk Officer. Effective date: 1 July 2026. Revision: rev 3.

## 1 Purpose and scope

This methodology sets out how Sahra Gulf Bank measures expected credit loss (ECL) under IFRS 9 for all loans and advances held at amortised cost, across the Wholesale, SME and Retail segments. It applies to every product in the product catalogue: Corporate Term Loan, Trade Finance, Project Finance, SME Working Capital, Residential Mortgage, Personal Loan, Credit Card and Auto Loan. Staging is governed by Credit Policy CP-03 and the SICR Standard RP-SICR-02; this document covers measurement only.

ECL is calculated account by account at every month-end. The ECL staging table holds one row per account per snapshot date; the series starts on 31 July 2025 and has 17 month-end snapshots to date.

## 2 Probability of default

Two probabilities of default are held for each account:

- **12-month PD** — the probability that the account defaults within the next twelve months. Used for Stage 1.
- **Lifetime PD** — the cumulative probability of default over the remaining contractual life, capped at the behavioural life for revolving products (Credit Card). Used for Stage 2.

Stage 3 exposures are in default, so their PD is set to 100 % for measurement. PDs are point-in-time and forward-looking: the through-the-cycle scorecard PD is conditioned on the macroeconomic scenarios in section 5.

## 3 Loss given default

Loss given default (LGD) is the share of exposure that is not expected to be recovered after default, net of discounted collateral and recovery cash flows. LGD is calibrated per product and held constant within a product until the next annual recalibration:

| Product | Segment | LGD |
|---|---|---|
| Corporate Term Loan | Wholesale | 40% |
| Trade Finance | Wholesale | 30% |
| Project Finance | Wholesale | 35% |
| SME Working Capital | SME | 50% |
| Residential Mortgage | Retail | 20% |
| Personal Loan | Retail | 65% |
| Credit Card | Retail | 80% |
| Auto Loan | Retail | 45% |

Unsecured retail products carry the highest LGD (Credit Card and Personal Loan). Residential Mortgage benefits from first-lien property collateral valued under the Collateral Valuation Policy RP-COL-06.

## 4 Exposure at default

Exposure at default (EAD) is the expected gross carrying amount at the time of default. For amortising loans it equals the outstanding balance plus accrued interest. For revolving and contingent products (Credit Card, Trade Finance, undrawn SME Working Capital lines) EAD adds a credit conversion factor applied to the undrawn limit. EAD is never lower than the outstanding balance.

## 5 Forward-looking scenarios

ECL is the probability-weighted average of three macroeconomic scenarios. The scenario set in force is **MS-2026H2**, approved by the ECL Committee and effective from 1 July 2026:

| Scenario | Weight |
|---|---|
| Baseline | 50% |
| Upside | 20% |
| Downside | 30% |

Key variables are non-oil GDP growth, the oil price, the interbank rate and residential property prices for each country in the footprint. Scenario set MS-2025H2 (baseline 55 %, upside 15 %, downside 30 %) is superseded and must not be used.

## 6 Measurement by stage

- **Stage 1:** ECL = 12-month PD × LGD × EAD.
- **Stage 2:** ECL = lifetime PD × LGD × EAD, discounted at the effective interest rate.
- **Stage 3:** ECL = LGD × EAD, with interest recognised on the net carrying amount.

Post-model adjustments are made only under the Management Overlay Policy RP-PMA-04 and are reported separately from modelled ECL.

## 7 Governance

The methodology is reviewed annually by Model Validation under the Model Risk Management Standard MG-MRM-01. Any change to LGD calibration, scenario weights or the staging logic is a material model change and needs ECL Committee approval before it is applied.
