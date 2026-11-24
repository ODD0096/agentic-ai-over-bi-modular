# Module structure — proposal (for approval)

Status: **approved 8 Nov 2026; steps 1–3 built** (the platform, `credit_risk`, and Azirra's five placeholder modules). Steps 4–5 follow.

## V3.1 modularity and Harness upgrade clarification

**Current owner decision:** [Company Brain / modular access](architecture/COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md) · [Harness V3.1 technical upgrade](architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md) · [current roadmap](../ROADMAP.md). Keep the **nine stable business module IDs / 52 catalog features** in `modules/_platform/catalogue.yaml`. Modules are logically separate through Workspaces, capabilities, workflow templates, approved data/product contracts, skills, tests and entitlement scopes. A module is **not automatically a separate running autonomous agent, service or physical database**.

**Module access (target):** ordinary members need explicit grants to one or more enabled modules; CFO and organization Admin see all tenant-enabled modules but may not bypass business approvals, object/entity/BU classifications or segregation of duties. Every registered module may publish certified, source-backed facts and values to the central **Company Brain** (the authorized agent data-discovery/serving layer); its original source records stay traceable in the module's logical schema/store. Data and agent tools cannot cross module rights simply by being shared platform code.

**Agent Harness upgrade (planned):** `DIRECT` engine calls, registered bounded `AI_FUNCTION`, Workspace-owned `WORKFLOW`, and bounded investigative `AGENT`, using existing Deep Agents/LangGraph/Gateway and per-run allowed tools/skills. It does not change what existing module files mean without actual source/test updates.


## Why

Frontier Finance sells **modules**: business functions from the module map (Planning & Performance, Revenue &
Commercial, Cost & Profitability, Record-to-Report, Order-to-Cash, Procure-to-Pay, Cash & Treasury, Risk, Tax &
Compliance, Industry Extensions). A module is switched on and configured **per client**. The ECL narrator is one such
module (08.01 Financial risk / 05.06 Credit losses). Today its pieces are spread across the code base:
dashboards in a client's pack, prompts inside Python files, evals in a test module, agents in a shared file. The aim:
**one folder per module that holds everything the module is** — dashboards, data contract, ERD, agents, skills,
prompts, tests and evals — so a module can be read, reviewed, tested and shipped on its own.

## Today

- **Built (steps 1–2):** `modules/_platform/` — `contract.py` (module.yaml loader and validation), `registry.py`
  (discovers `modules/*`; the folder wins over a same-named entry in `packs/modules.yaml`), `providers/` (`openai.py`
  uses only the OpenAI SDK, `anthropic.py` only the Anthropic SDK; without `OPENAI_API_KEY` the OpenAI provider goes
  to the Claude CLI proxy through the OpenAI SDK), `guidance.py` (a module's prompt files for the shared pipeline) and
  `evals/run.py`.
- **`modules/credit_risk/`** holds the whole ECL narrator: `module.yaml`, `data/contract.yaml` (entity `loan_book`),
  `data/erd.mmd`, `data/bindings/sahra_gulf_bank.yaml` (the bank's tables mapped onto the contract),
  `dashboards/ecl_narrator.yaml` (tiles on the contract), `agents/`, `prompts/` (analysis, Arabic, report and canvas
  guidance, moved out of Python), `skills/`, `evals/` and `tests/`. The engine (`packs/dashboards.py`) serves its
  dashboards for every organisation that switches the module on and has a binding; the old
  `packs/content/sahra_gulf_bank.yaml` is gone.
- **Step 3:** Azirra's dashboards are five module folders — `executive`, `operations` (two dashboards), `commercial`,
  `supply_chain`, `hse` — each marked `status: placeholder` until reworked. Each has a contract of entities with the
  columns its tiles read (generated from the warehouse's own column list by `dev_tools/build_azirra_modules.py`;
  meanings come from the column names because the warehouse has no comments), Azirra's binding (one `AS NOT
  MATERIALIZED` CTE per entity, so indexes keep working), an ERD from the foreign keys, its dashboards on the
  entities only, a tile analyst with its analysis prompt and house style, evals (figures and a judged analysis) and
  tests through `modules/_platform/testing.py` (every table a query reads is an entity or a CTE; every binding maps
  every contract column). All 128 tile renders (2 periods × 2 division settings) gave the same rows before and after
  the move. `packs/content/demo_mena_energy_001.yaml` keeps only Azirra's organisation-wide settings (as-of date,
  glossary, targets, data version, source names, the division filter); `packs/modules.yaml` keeps the functions and
  the order of the modules.

Run the checks:

```
pytest modules                                                  # contract, registry, bindings, prompts (no model)
python -m modules._platform.evals.run credit_risk --tenant sahra_gulf_bank   # figures + judged analyses
```

The first eval run (8 Nov 2026): 5 of 6 cases pass — the four figure cases match exactly, the country analysis scores
4.2; the stage analysis scores 3.4 against a pass bar of 4.0 and is left failing as a finding.

## The proposal

```
modules/                                   # one folder per module, the same shape for each
  _platform/                               # what every module uses (not a module itself)
    contract.py                            #   module.yaml schema + loader + validation
    registry.py                            #   discovers modules/*, exposes them to the engine and Admin → Modules
    providers/                             #   one SDK per file: anthropic.py (Anthropic SDK), openai.py (OpenAI SDK),
                                           #   cli_proxy.py (today's proxy); a module picks per agent, never imports an SDK
    evals/                                 #   the eval runner (cases → run → judge → report), shared by all modules
  credit_risk/                             # 08.01 + 05.06 — the ECL narrator
    module.yaml                            #   id, title, features it implements, business functions, required data contract,
                                           #   settings schema (thresholds…), default dashboards, profile variants
    data/
      contract.yaml                        #   the logical model the module reads: entities + columns + meaning
                                           #   (e.g. loan_snapshot: snapshot_date, account_id, outstanding, ead,
                                           #   stage, pd_12m, lgd, ecl, product, region, country, sector, customer)
      erd.mmd                              #   the logical ERD (Mermaid), rendered in the docs and the admin view
      bindings/                            #   per client: how its own tables map onto the contract (SQL views/CTEs)
        sahra_gulf_bank.yaml               #   → today's `with:` block of the bank's pack moves here
    dashboards/
      ecl_narrator.yaml                    #   tiles on the CONTRACT (not on client tables), evidence queries,
                                           #   `when:` variants — identical for every client that binds the contract
    agents/
      analyst.yaml                         #   role, tools (read / propose only), provider + model, skills it uses
      report_writer.yaml
    prompts/                               #   every prompt as a versioned file (+ Arabic variants), no prompt in code
      insights.system.md
      insights.ar.md
      report.system.md
      judge.rubric.md
    skills/                                #   house-style skills a person can pick (AI Insights, report narrative)
    evals/
      cases.yaml                           #   questions + expected SQL/figures on the contract, tile-analysis cases
      rubric.yaml                          #   what the judge scores and the pass bar
    tests/                                 #   unit tests: contract validates, every tile renders on the contract,
                                           #   bindings cover the contract, prompts load, grounding holds
    ui/                                    #   only if the module needs its own renderer (most do not)
    README.md                              #   what the module does, its features, its settings, how to bind it
  operations/  commercial/  supply_chain/  hse/  executive/      # Azirra's current dashboards, same shape
  budgeting_analysis/                      # 01.01 — the next module, built in this shape from the start
```

**How a client gets a module**: Admin → Modules switches it on; the client's **binding** maps its tables onto the
module's data contract (written once per client, checked by the module's tests: every contract column is bound); the
module's dashboards, agents and prompts then work unchanged. Profile variants (`when:`) handle nuances such as EBITDA
only for commercial entities. Settings (thresholds, default period, default dashboards) are per client in the admin.

**Two providers, one interface**: `providers/anthropic.py` uses only the Anthropic SDK, `providers/openai.py` only the
OpenAI SDK; agents name a provider and model in `agents/*.yaml`; the runner never imports an SDK directly. The proxy
stays as a third provider for local demos.

**ERD**: one platform ERD (organisations, modules, settings, people and functions, assignments, audit, dashboards
people make, saved analyses, predictions) in `docs/erd/platform.mmd`, and one logical ERD per module in its
`data/erd.mmd`. Both are checked against the database in a test (every table and column in the ERD exists).

**Tests and evals**: `pytest modules/<id>/tests` for each module (no model needed); `python -m
modules._platform.evals run <module> --tenant <id>` runs the eval cases through the real pipeline and the judge, and
writes a report (also shown under Tests in the app). CI runs all module tests; evals run on demand and nightly.

## The move, in steps (each a commit, the app working after each)

1. `modules/_platform` (contract, registry, providers incl. OpenAI and Anthropic) and the eval runner; the engine
   reads modules from the registry instead of `packs/modules.yaml`.
2. `credit_risk`: contract + ERD + the bank's binding, dashboards rewritten on the contract, prompts and skills moved
   out of Python, its evals and tests; the bank keeps working unchanged.
3. Azirra's five modules the same way (their dashboards on contracts, Azirra's binding).
4. `budgeting_analysis` as the first module built in this shape (with commercial vs government variants).
5. Admin → Modules shows each module's README, ERD, settings schema and eval results; docs and ERDs generated.

## Decisions needed

- **Approve the folder shape** above (or name changes).
- **OpenAI SDK**: an OpenAI API key is needed in `.env` to use it; until then agents keep the Claude CLI proxy.
- **Contract strictness**: a client without a full binding cannot switch the module on (proposed), or can with the
  unbound tiles hidden.
