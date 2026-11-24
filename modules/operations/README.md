# Operations (placeholder)

For operations, executive. Production, uptime, processing capacity and downtime. A placeholder module: it serves Azirra Basin Energy's dashboards
today and will be reworked.

| Folder | Holds |
|---|---|
| `module.yaml` | the dashboards' order, the division filter, the as-of date |
| `data/contract.yaml`, `data/erd.mmd` | the entities the dashboards read, their columns, and how they join |
| `data/bindings/<tenant>.yaml` | how an organisation's own tables map onto the entities |
| `dashboards/` | field-well, gas-processing — on the contract only |
| `agents/`, `prompts/`, `skills/` | the tile analyst, its analysis guidance and house style |
| `evals/` | figure cases and a judged analysis |
| `tests/` | the module follows the contract |

**Switch it on for a client.** Write `data/bindings/<tenant_id>.yaml` mapping its tables onto every entity in
`data/contract.yaml` (the tests check every column is bound), then Admin → Modules → Operations → On.

**Check it.** `pytest modules/operations/tests`, then `python -m modules._platform.evals.run operations --tenant <tenant_id>`.
