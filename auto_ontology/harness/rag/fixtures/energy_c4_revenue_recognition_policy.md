SYNTHETIC DEMO DOCUMENT — Azirra Basin Energy is a fictional company; every party, person and term in this document is invented.

# Accounting Policy ENG-POL-REV-01 — Revenue recognition for crude oil and sales gas

Owner: Group Controller. Approved by the Audit Committee (fictional). Effective 1 January 2026, revision 2.

## 1 Purpose and scope

This policy sets out when and at what amount Azirra Basin Energy recognises revenue from the sale of crude oil and sales gas. It applies to every sales contract held in the commercial contract register (system of record: the commercial CRM, schema crm_contracts). At the effective date of this revision the register holds 19 contracts: 3 crude term contracts (contract type crude_term), 6 crude spot contracts (crude_spot) and 10 gas sales contracts (gas_sales). Condensate, NGL and third-party tolling are out of scope and are covered by separate procedures.

## 2 Performance obligation

Each cargo of crude oil lifted at a crude terminal, and each gas day of sales gas delivered at a gas plant outlet flange, is a distinct performance obligation. Control passes to the buyer:

- for crude oil, when the cargo passes the loading-arm flange at the delivery facility named on the contract (Saffa Crude Terminal FAC-TSF or Nabk Crude Terminal FAC-TNB);
- for sales gas, at the custody-transfer meter of the delivering plant (East Gas Plant FAC-EGP or West Gas Plant FAC-WGP), gas day by gas day.

No revenue is recognised on nominations alone. A customer gas nomination is an operational forecast, not a delivery.

## 3 Transaction price

### 3.1 Crude oil

The price of every crude contract is the Gulf Marker Synthetic crude benchmark (benchmark id GMS), averaged over the pricing window agreed in the contract, plus or minus the contract's fixed price differential in US dollars per barrel. The differential is the value held on the contract record; commercial staff may not override it on an invoice. All crude contracts are denominated in US dollars.

### 3.2 Sales gas

The price of every gas sales contract is the regional gas hub index (benchmark id GAS_HUB) in US dollars per MMBtu, plus or minus the contract's differential per MMBtu. Gas contracts may be denominated in USD, AED, SAR or OMR; the contract currency is held on the contract record and the translation rules are in policy ENG-POL-FX-01.

### 3.3 Provisional pricing

Where the pricing window closes after the month end, the cargo is invoiced provisionally at the benchmark average available on the invoice date. The final price adjustment is recognised as revenue in the month the window closes, not as a correction of the earlier month.

## 4 Measurement and allocation to fields

Revenue is booked on the commercial invoice (erp_finance.commercial_invoice) and then allocated to producing fields for management reporting:

- crude oil: pro-rata to field oil delivered into the terminal's tanks;
- sales gas: pro-rata to field gas delivered to the plant inlet.

The allocation method text is stored on every monthly allocation row and must not be edited by hand. A field controller who disagrees with an allocation raises a reallocation request; the Group Controller approves it before the next close.

## 5 Contract changes

A new or replacement contract is a new record with its own contract id and its own effective dates. The old record is never edited to carry new terms. When a crude term contract is renewed at a different differential, the old contract's effective-to date is set to the day before the new contract starts, so that no cargo can be priced under two contracts.

## 6 Controls

| Control | Frequency | Performed by |
|---|---|---|
| Invoice price equals benchmark average plus contract differential | Every invoice | Commercial Director's team |
| Invoice currency equals contract currency | Every invoice | Accounts receivable |
| Sum of field allocations equals invoiced revenue by product | Monthly close | Group Controller |
| Expired contracts carry no invoices after effective-to date | Monthly close | Internal control |

## 7 Related documents

ENG-POL-FX-01 Foreign currency translation; ENG-CTR-0031 and ENG-CTR-0007 crude term contract summaries; FIN-12 Month-end close.
