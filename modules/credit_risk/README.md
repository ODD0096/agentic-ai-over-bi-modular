# Credit risk (IFRS 9) — the ECL narrator

Implements: 08.01 Financial risk · 05.06 Credit losses & reconciliation. For Risk, Finance and Executive.

**What it does.** The ECL narrator dashboard (exposure by stage, high-risk products, ECL by country and sector, stage
migrations, the largest stage 2/3 exposures, the ECL trend), an analysis behind
every tile that explains why ECL moved, and the credit-risk wording for canvas pages and reports.

| Folder | Holds |
|---|---|
| `module.yaml` | periods (MoM, 3M, QTD, YTD against month-end snapshots), filters, shared SQL |
| `data/contract.yaml`, `data/erd.mmd` | the logical model: `loan_book`, one row per account per month-end |
| `data/bindings/<tenant>.yaml` | how an organisation's own tables map onto `loan_book` |
| `dashboards/` | the dashboards, on the contract only |
| `agents/`, `prompts/`, `skills/` | the tile analyst, report writer and page writer, with every prompt as a file |
| `evals/` | figure and analysis cases, the judge's rubric |
| `tests/` | the module follows the contract |

**Switch it on for a client.** Write `data/bindings/<tenant_id>.yaml` mapping its tables onto `loan_book` (every
contract column; the tests check it), then Admin → Modules → Credit risk → On.

**Check it.** `pytest modules/credit_risk/tests` (no database), then
`python -m modules._platform.evals.run credit_risk --tenant <tenant_id>` (the real pipeline and the judge).
