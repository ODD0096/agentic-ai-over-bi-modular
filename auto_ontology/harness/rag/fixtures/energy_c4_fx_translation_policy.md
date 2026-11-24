SYNTHETIC DEMO DOCUMENT — Azirra Basin Energy is a fictional company; this policy is invented for a demo.

# Accounting Policy ENG-POL-FX-01 — Foreign currency transactions and translation

Owner: Group Controller. Effective 1 January 2026. Revision 1.

## 1 Functional and presentation currency

The functional and presentation currency of the group is the US dollar. All management reporting, budgets and KPIs are in USD.

## 2 Transaction currencies in use

Sales contracts, supplier orders and invoices are denominated in four currencies: USD, AED, SAR and OMR. The contract or supplier master record determines the currency of each transaction; it is not chosen at invoicing.

## 3 Rate source and rate table

One rate per currency per calendar month is held in the rate table (erp_finance.fx_rate), with an effective-from and effective-to date covering the month. Each row carries both the units of currency per US dollar and the US dollars per unit. The rates are loaded by treasury before the first invoice of the month is raised.

The three non-USD currencies are pegged to the US dollar. The rates applied for October 2026 were:

| Currency | Units per USD | USD per unit |
|---|---|---|
| AED | 3.6725 | 0.27229408 |
| SAR | 3.75 | 0.26666667 |
| OMR | 0.3845 | 2.60078023 |

## 4 Translation of transactions

A sales invoice or purchase order in a foreign currency is translated to USD at the rate of the month in which the invoice date or order date falls. The USD amount is stored on the transaction together with the rate used (fx_usd_per_unit), so that the translation can be repeated exactly.

## 5 Monetary balances at month end

Receivables and payables in AED, SAR and OMR are retranslated at the month-end rate. Because the currencies are pegged, differences are small; any FX difference above USD 50,000 in a month is explained in the close pack.

## 6 Peg break contingency

If a peg is changed or suspended, treasury loads a daily rate series for the affected currency from the first affected day, and the Group Controller decides, in writing, which rate applies to open contracts. Until that decision, invoices in the affected currency are held.

## 7 Controls

- The rate table has exactly one row per currency per month and no gaps.
- USD per unit equals one divided by units per USD to eight decimals.
- Every foreign-currency invoice carries the rate of its month.
