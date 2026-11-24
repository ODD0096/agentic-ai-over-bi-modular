<!--
SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->

# Frontier Finance (Agentic AI over BI)

> **AI Finance Cockpit.** This folder is the one working version of the app. What it is to become is the master
> outline in [`docs/specs/`](docs/specs/) (leading source, with the implementation mandate and the earlier ChatGPT
> specs); what is built and what is not is in
> [`docs/architecture/REQUIREMENT_TRACEABILITY.md`](docs/architecture/REQUIREMENT_TRACEABILITY.md), where each part of
> the outline's target tree lives in [`docs/architecture/REPOSITORY_MAP.md`](docs/architecture/REPOSITORY_MAP.md), and
> the **current priority roadmap** in [`ROADMAP.md`](ROADMAP.md) (starts with Variance and Predictive/Financial Forecasting), and the executed delivery record in [`docs/architecture/IMPLEMENTATION_LEDGER.md`](docs/architecture/IMPLEMENTATION_LEDGER.md).
> Running it: [`docs/operations/`](docs/operations/).

**Current implementation:** a multi-tenant BI and finance application with a working AI analyst, module Workspaces, financial engines and Work features. **Planned product direction:** an AI-native modular enterprise finance platform with a V3.1 Chief of Staff Harness and Company Brain as the certified business truth. Each organisation gets its own database, its own catalog and
ontology, curated dashboards, dashboards of its own, PowerPoint export and weekly reports, an AI chat that answers in
SQL over its own data (every figure checked against the result rows), governed **Predictive Intelligence**
(AI-proposed forecasts, backtests, validation and approval, forecast widgets), a **Budgeting & FP&A** module and a
**Work** platform where people and agents carry processes through gates with evidence.

It runs on your laptop with Docker Compose and ships with four invented demo organisations:

| Organisation | What it is | Database | App name |
|---|---|---|---|
| **Azirra Basin Energy** | fully synthetic integrated oil and gas company: wells, gas plants, pipelines, cargoes, invoices, maintenance, HSE, five years of history | `demo_mena_energy_001` | Agentic AI over BI |
| **Sahra Gulf Bank** | fictional bank with an IFRS 9 expected credit loss (ECL) loan portfolio | `mena_ecl` | ECL Narrator |
| **Cedarline Group** | fictional distribution and logistics group: ERP-style ledger, PR/PO/GR/invoices, HR, treasury | `cedarline_group` | Frontier Finance (Budgeting & FP&A) |
| **Qarnet Energy Group** | fictional integrated oil and gas group (amounts in AED), same ERP-style data | `qarnet_energy_group` | Frontier Finance (Budgeting & FP&A) |

Every company, person and figure in them is made up. The one exception is Peer Benchmarking, which reads real
SEC filings of US-listed companies; these are shown only as *Peer A, Peer B …* (the key is in
[`modules/budgeting_fpa/peers/README.md`](modules/budgeting_fpa/peers/README.md)).

> Based on [NVIDIA Auto-Ontology](https://github.com/NVIDIA/auto-ontology) (Apache-2.0). See [Attribution and licence](#attribution-and-licence).

## Agent Harness V3.1 — planned upgrade (not yet fully implemented)

> **For contributors and partners:** Frontier Finance is **upgrading** its existing Chief of Staff / Agent Harness from the V2 foundation toward **V3.1**. The design and backlog are documented, but the full runtime, UX and cross-module integrations are **not shipped** merely because these docs exist. **Do not rebuild or replace** Deep Agents, LangGraph, the Capability Gateway, Work Engine, existing financial engines or our **Claude Opus 5.5** PowerPoint runner.

**Why:** the product is evolving from a multi-tenant BI app with an AI analyst into a **modular, AI-native finance platform**. Dashboards monitor, **module Workspaces own financial work and human approvals**, and the Chief of Staff coordinates questions and complex investigation. All use the same governed finance capabilities and **Company Brain**, the certified business knowledge and value-serving layer.

| Already present (to reuse) | What the V3.1 upgrade adds |
|---|---|
| Deep Agents + LangGraph Postgres checkpoints, Gateway and restricted Sidekick tools | Explicit `DIRECT` / `AI_FUNCTION` / `WORKFLOW` / `AGENT` selection; minimal approved skills/tools; real execution inspector |
| Forecast/variance/FP&A code, Work Engine and modular FP&A workspaces | Engine correctness P0/P1 fixes; shared source- and version-pinned finance contracts; **Workspace-owned** WS1–WS9 workflows |
| Semantic ontology, metrics and document search | **Company Brain-first** certified business objects and values; source lineage, versioned approval state and permission-filtered agent discovery |
| Tenant modules, Work roles and Admin access settings | **Explicit module assignment** for ordinary users; CFO and Org Admin can access all tenant-enabled modules, subject to data scope, classification and approval rules |
| Existing Designed Deck / Opus 5.5, chat export, memory and partial traces | Verified native editable PowerPoints, versioned artifacts in each conversation, background completion notifications, opt-in user memory and independent audit/telemetry/evals |

### Intended architecture (logical, not an assertion of deployment)

```mermaid
flowchart TD
    D["Dashboards"] --> API["Authorized module APIs / finance capabilities"]
    W["Module Workspaces + business approvals"] --> API
    C["Chief of Staff"] --> H["Harness V3.1: mode selection, tools, skills, checkpoints"]
    H --> B["Company Brain: certified, scoped business truth"]
    H --> G["Governed Capability Gateway"]
    API --> E["Variance / Forecasting / Three-Statement / other engines"]
    G --> E
    E --> S[("Source records + finance versions")]
    S -->|"audited, approved publication"| B
    B --> API
```

**Build order:** [Variance Engine P0/P1 → Predictive Forecasting P0/P1 → FP&A Three-Statement and Latest Estimate → certified Company Brain + access → complete Workspaces and Chief of Staff](ROADMAP.md). Company Brain contracts, module permissions and audit start in parallel; do **not** wait until the agent UX phase to secure finance facts.

**Technical documentation index:** [Architecture & engineering guide](docs/architecture/README.md). **Start here:** [technical Harness upgrade implementation contract](docs/architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md) · [10 V3 experiences](docs/architecture/CHIEF_OF_STAFF_HARNESS_V3_EXPERIENCE_AND_ROADMAP.md) · [Company Brain and modular access](docs/architecture/COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md) · [V3 evaluation gates](docs/architecture/CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md) · [FP&A nine-workspace blueprint](docs/product/BUDGETING_FPA_WORKSPACE_BLUEPRINT_V3.md).

**Deployment reality:** source reviews and old successful tests describe *existing parts*; new capability names, Company Brain publication, background workers, module default-deny and artifact indexes are **target contracts** until tested and tracked in the [Implementation Ledger](docs/architecture/IMPLEMENTATION_LEDGER.md).


## What you can do

- **Chat / Home** — ask questions in plain language ("Why did profitability weaken in Eastern Operations despite
  stable production?"). The agent finds the tables through the catalog and ontology (semantic layer), writes and
  checks SQL, runs it on the organisation's own database only, and answers with figures, a chart and the query (an answer
  with two categories, e.g. product and counterparty, is drawn as bars per group; a pivoted result is turned back
  into rows first). Next to the model picker, **Visuals** chooses Standard (OpenUI) or Interactive answers; above each
  chart, the reader can switch between that view, bars, line, donut and table; a view that
  does not suit the rows (a line without dates, a donut with more than 8 parts or negative amounts) is disabled and says
  why. Rate an answer with thumbs or in detail; ratings are kept per person.
  The home page shows the largest movements on the dashboards and suggested questions.
- **Dashboards** — six curated dashboards for Azirra (Overview, Fields and wells, Gas processing, Commercial margin,
  Supply chain, Safety and environment), each tile one read-only query with its sources named; period and division
  filters; a switcher to move between them; **✦ Analyse** on every tile opens it large with a saved AI analysis
  (why it is flagged, what to do, the evidence), every figure checked against the tile's rows.
- **Your own dashboards** — describe one (**+** → *What should it show?*) and the agent composes it from your
  organisation's tiles plus checked AI tiles; or build from the tile library, add an approved forecast, or **Ask AI for a tile** (one
  validated SELECT on your own tables); rename, reorder, share with your organisation.
- **Export and Reports** — download one or all dashboards as a consulting-style PowerPoint deck (action titles,
  chart and table, takeaways, an executive summary), built from the dashboards' own queries in a second or two;
  schedule a weekly deck under **Reports**; pick a writing style (built-in skills or your organisation's prompts) that
  rewrites titles only with figures from the data.
- **Predictive Intelligence** (Forecasts, Admin) — the model proposes forecast targets from the ontology; the platform
  backtests baselines, AutoETS/AutoARIMA/Theta and gradient-boosting models (also with **drivers** chosen from other
  sources, e.g. temperature or plant output); a step-by-step wizard takes a proposal to production; approval by an
  administrator or by separate roles; SHAP driver analysis per month and each driver against the forecast (X against
  Y); official forecasts with intervals become widgets and dashboard tiles.
- **One dashboard engine for every organisation** — dashboards are modules per business function (Credit risk
  (IFRS 9) for the bank; Executive, Operations, Commercial, Supply chain, HSE for Azirra) that adapt to the
  organisation's profile (e.g. EBITDA only for commercial entities). Tasks, automations, tests and canvas work
  for every organisation on its own data; each organisation's admin manages who sees which dashboard
  (Settings → Dashboards).
- **Home and Work** — Home is a cockpit: the work waiting for you, insight cards and the approvals in your queue.
  **Work** shows every task, approval and blocker across processes; processes run from published templates (Admin →
  Processes) through gates decided by a named person with a reason; an agent prepares a decision package whose every
  claim is checked against its evidence. **Projects** show the workspaces as cards with their stage line and gate
  marks (**+ New project** opens a wizard). Business roles and policies are set per organisation (Admin → Work roles,
  Work policies). Details: [docs/work/STATUS.md](docs/work/STATUS.md).
- **Budgeting & FP&A** (Cedarline, Qarnet) — dashboards for Planning (budget, forecast, scenarios, workforce,
  drivers), Budget Control (available budget, PR → PO → GR → invoice lineage, transfers), Actuals & Variance (EBITDA
  bridge, material variance cases) and Peer Benchmarking; planning workspaces (FY budget, rolling forecast, business
  case, staffing) that move through stages and gates with an agent review after each gate. Details:
  [docs/fpa/RUN_AND_VERIFY.md](docs/fpa/RUN_AND_VERIFY.md).
- **One definition per metric** — revenue, production, ECL and the other KPIs are defined once per module
  (`modules/<module>/metrics.yaml`, versioned in the store); dashboard cards, tile pop-ups and the chat read the same
  definition. Admin → Data → Metrics lists them with their versions, compiled SQL and conflicts; a change is proposed
  with a reason and approved (by someone else when roles are separated). Details:
  [docs/metrics/README.md](docs/metrics/README.md).
- **Checked chat answers** — the chat recognises a data question from the organisation's own vocabulary (its metrics,
  terms, tables and dimension values); every figure in a written answer is checked (sign, unit, scale, digits)
  against the result rows, and a sentence whose figure fails is removed rather than shown.
- **Catalog** — Discovery, Terms, Analysis, Exploration: the tables, columns, descriptions and relationships the
  ontology was built from.

Organisations are isolated: a person belongs to one organisation, sees only its data, and a request for another
organisation's data is refused and recorded ([docs/TENANTS_AND_PACKS.md](docs/TENANTS_AND_PACKS.md)).

## Architecture

All services are in [`docker-compose.yml`](docker-compose.yml) and are published on `127.0.0.1` only.

| Service | Container | Port | What |
|---|---|---|---|
| Web app (Next.js) | `auto-ontology-frontend` | **3000** | the user interface, sign-in (Better Auth) |
| API (FastAPI) | `auto-ontology` | 3001 | chat agent, catalog, dashboards (packs), predictions, reports |
| Ingestion service | `auto-ontology-ingestion-service` | 3002 | reads the source databases into the catalog, embeds it, compiles the semantic layer |
| Postgres 17 + pgvector | `postgres` | `POSTGRES_PORT` (5432) | app data, catalog, vectors **and** the demo databases (the bank's, Azirra's warehouse and its five source systems) |
| Collaboration (Hocuspocus) | `ecl-narrator-collab` | 1234 | live editing of the bank's narrated pages |
| pgAdmin (optional) | `pgadmin` | 5050 | database browser |
| one-shot jobs | `auto-ontology-migrate`, `auto-ontology-frontend-migrate` | — | database migrations at start-up |

Databases in the one Postgres: `auto_ontology` (app + catalog + vectors), `platform_store` (organisations, dashboards,
predictions, reports), `ecl_narrator` (bank workspace), `mena_ecl` and `demo_mena_energy_001` (the demo sources).
Prediction artefacts live in the `predict_data` volume.

## Quick start

**Prerequisites:** Docker Desktop (or Docker Engine + Compose v2) on macOS or Linux, **8 GB of memory** for Docker,
about 15 GB of disk, git. Optional: a model API key (see step 3).

```bash
# 1. clone
git clone https://github.com/ayoubse/Agentic-AI-over-BI.git
cd Agentic-AI-over-BI

# 2. settings
cp .env.example .env

# 3. a model (optional, for the AI features): put a free NVIDIA API catalog key (https://build.nvidia.com)
#    in .env as DEFAULT_MODELS_API_KEY=nvapi-...   Other providers: docs/QUICKSTART.md

# 4. start (first run: 15-30 minutes for the builds and the demo data)
./scripts/start-demo.sh
```

Open **http://localhost:3000**. On the login page, **Quick sign-in** lists the demo accounts:

| Account | Organisation | Role |
|---|---|---|
| Administrator (`AUTO_ONTOLOGY_ADMIN_EMAIL`) | Sahra Gulf Bank | admin |
| `azirra.demo.admin@demo.example` | Azirra Basin Energy | admin, model developer |
| `leena.haddad@demo.example` | Azirra | business owner |
| `maya.fares@demo.example` | Azirra | model validator |
| `hala.nasser@demo.example` | Azirra | approver |
| `rania.aziz.validation@demo.example` | Sahra Gulf Bank | model validator |
| `faisal.alrashid.cro@demo.example` | Sahra Gulf Bank | approver |

The passwords were generated into your `.env` (`*_PASSWORD`). Quick sign-in works only on `localhost` with
`QUICK_LOGIN=1`.

What `start-demo.sh` does (idempotent, safe to run again): checks Docker; creates `.env` and fills empty passwords and
secrets with random values; `docker compose up -d --build`; waits for health; generates both demo databases inside
the backend container (only when missing); creates the demo accounts through the app's admin API and puts each person
in their organisation; ingests both databases into the catalog and waits for it; seeds the Predictive Intelligence
demo. Details: [docs/QUICKSTART.md](docs/QUICKSTART.md).

### Budgeting & FP&A and the Work cockpit (optional)

`start-demo.sh` sets up Azirra and the bank. Cedarline and Qarnet, their FP&A workspaces and the Cockpit work for each
quick sign-in account are set up separately, after it (the agent reviews need a model; a few minutes):

```bash
# the two warehouses, then a read-only login role per warehouse (re-run the second after every --reset)
docker compose exec -T -e DEMO_PG_HOST=postgres auto-ontology python - --load --reset < modules/budgeting_fpa/data/fixtures/generate.py
sh scripts/fpa_readonly_roles.sh && docker compose up -d --no-deps --force-recreate auto-ontology
# accounts, connections, templates and the demo workspaces, taken through their real gates (idempotent)
docker compose exec -T auto-ontology python - < scripts/fpa_demo_setup.py
# open Cockpit work with an AI-prepared decision package for every quick sign-in account (idempotent)
docker run --rm -u root --network auto-ontology_default --env-file .env -e POSTGRES_HOST=postgres \
  -e PYTHONPATH=/app -v "$PWD":/app -w /app --entrypoint python auto-ontology:latest scripts/cockpit_demo_setup.py
```

Quick sign-in then also lists the Cedarline and Qarnet people (Head of FP&A, analyst, controller, budget owners …);
they share the generated `FPA_DEMO_PASSWORD` in `.env`. Details: [docs/fpa/RUN_AND_VERIFY.md](docs/fpa/RUN_AND_VERIFY.md).

### What needs a model

| Works without a model | Needs a model (chat + 2048-dim embeddings) |
|---|---|
| curated and your own dashboards (library and forecast tiles), PowerPoint export, weekly reports, the catalog listing, prediction experiments, backtests, governance, forecasts and widgets (targets defined by hand) | AI chat, suggested questions, **Ask AI for a tile**, prediction discovery, semantic compilation of the ontology, the bank's AI insights and decks |

The settings for models are in [`.env.example`](.env.example): NVIDIA API catalog (simplest: one key for chat,
embeddings and reranking) or any OpenAI-compatible chat endpoint plus NVIDIA embeddings. Both explained in
[docs/QUICKSTART.md](docs/QUICKSTART.md#3-a-model-for-the-ai-features).

## Demo data

Everything is synthetic and regenerated deterministically from code:

- **Azirra Basin Energy** — [`dev_tools/gen_azirra_energy.py`](dev_tools/gen_azirra_energy.py) (seed 42173,
  profiles `small` / `medium` / `large`): a warehouse database with one schema per invented source system (`well_ops`, `petro_scada`,
  `eam_maint`, `logistics_tms`, `crm_contracts`, `erp_finance`, `hse_portal`, `env_reporting`, `market_context`,
  `demo_meta`, …), about 320,000 rows in `medium`, with a built-in story (a compressor failure after deferred
  maintenance, a wider contract discount, a lower benchmark price), plus five source-system databases (SAP S/4HANA,
  SCADA historian, Maximo, HSE, commercial; [`scripts/split-azirra-sources.sh`](scripts/split-azirra-sources.sh)).
  Dashboards: the placeholder modules `modules/executive`, `operations`, `commercial`, `supply_chain` and `hse`
  (Azirra's tables mapped in each module's `data/bindings/demo_mena_energy_001.yaml`).
- **Sahra Gulf Bank** — [`dev_tools/gen_mena_ecl.py`](dev_tools/gen_mena_ecl.py) (800 accounts, month-end ECL
  snapshots Jul 2025 – Jun 2026) extended to Nov 2026 by [`dev_tools/extend_mena_ecl.py`](dev_tools/extend_mena_ecl.py).
  Dashboards: the Credit risk module, [`modules/credit_risk/`](modules/credit_risk/README.md) (one folder per module:
  dashboards, data contract and bindings, ERD, agents, prompts, skills, tests, evals —
  [`docs/MODULE_STRUCTURE.md`](docs/MODULE_STRUCTURE.md)).
- **Cedarline Group and Qarnet Energy Group** — [`modules/budgeting_fpa/data/fixtures/generate.py`](modules/budgeting_fpa/data/fixtures/generate.py):
  a warehouse each (general ledger and balances, purchase requisitions, orders, receipts and invoices, HR, treasury,
  market series), bound onto the module contract in `modules/budgeting_fpa/data/bindings/<tenant>.yaml`. Dashboards and
  engine: [`modules/budgeting_fpa/`](modules/budgeting_fpa/).
- **Corvane Energy Group** (the FP&A cockpit: Forecast & Outlook, Scenario Planning, Performance & Variance) —
  [`dev_tools/gen_corvane_fpa.py`](dev_tools/gen_corvane_fpa.py) (`--reset --split`): a warehouse of 49 tables and five
  source-system copies, with the FY27 budget, the scenario presets and a legacy archive back to Jan 2022 the forecasts
  train on; set up in the app by [`scripts/corvane_app_setup.py`](scripts/corvane_app_setup.py). Steps:
  [docs/HANDOVER_DATA.md](docs/HANDOVER_DATA.md#b-rebuild-from-code).
- **Predictions** — [`dev_tools/seed_azirra_predict.py`](dev_tools/seed_azirra_predict.py) walks the governance flow
  through the API as the demo people (discovery, specifications, experiments, validation, sign-off, approval,
  production, official forecasts, widgets).

Regenerate: `./scripts/start-demo.sh --fresh` (rebuilds both demo databases and re-seeds the predictions), or one part:

```bash
docker compose exec -T -e DEMO_PG_HOST=postgres auto-ontology python - --profile medium --reset < dev_tools/gen_azirra_energy.py
docker compose exec -T auto-ontology python - < dev_tools/seed_azirra_predict.py
```

## Stop, start, reset

```bash
./scripts/stop-demo.sh     # stop; all data stays in Docker volumes
./scripts/start-demo.sh    # start again (fast after the first time)
./scripts/reset-demo.sh    # delete containers AND volumes (all data), then start from scratch; .env is kept
```

## Handing over the data

The data is not in git: it lives in Docker volumes (Postgres with every warehouse, the catalog, the accounts and the
predictions' governance; the model files) and the settings in `.env`. To hand the project over so the receiver starts
working straight away with the same organisations, accounts, approved models and forecasts:

```bash
# on this machine: package the data into handover-data/ (git-ignored; holds secrets: share it privately)
./scripts/make-handover.sh
# on the receiving machine, in a clone of this repository
git checkout "$(cat /path/to/handover-data/COMMIT)"
./scripts/restore-handover.sh /path/to/handover-data     # restores, builds, starts; then http://localhost:3000
```

What is in the folder, the AI settings on another machine, the same steps by hand, and how to rebuild the data from
code instead (everything is synthetic and deterministic; only the approval history needs the copy):
[docs/HANDOVER_DATA.md](docs/HANDOVER_DATA.md).

## Troubleshooting

- **The AI features say "not available" after a restart**: the Claude CLI proxy on `127.0.0.1:8787` is not running.
  It is not part of this repository; start it the way you run it (the owner's `~/tools/start-ecl-narrator.sh`
  starts Colima, the proxy, the test runner and the app).

- **Port already in use.** Postgres: you probably run a local Postgres on 5432. Set `POSTGRES_PORT=55432` in `.env`
  (only the host-side port changes; the app talks to Postgres inside Docker) and run the script again. Other ports
  (3000, 3001, 3002, 5050, 1234) are fixed in `docker-compose.yml`: stop what uses them (`lsof -nP -iTCP:3000
  -sTCP:LISTEN`) or change the left-hand side of the `ports:` line (for 3000 also set `APP_URL` to the new address).
- **Builds fail or containers restart / get killed.** Give Docker at least 8 GB of memory (Docker Desktop → Settings
  → Resources) and 15 GB of disk. The frontend build is the heaviest step. `docker compose logs -f <service>`.
- **Apple Silicon.** Supported natively (arm64 images and wheels). If a build ever pulls an amd64-only layer, start with
  `DOCKER_DEFAULT_PLATFORM=linux/amd64 ./scripts/start-demo.sh` (slower, emulated).
- **Linux.** Use Docker Engine with the Compose plugin; run as a user in the `docker` group.
  `host.docker.internal` (only used by the owner's optional local model proxy) needs
  `extra_hosts: ["host.docker.internal:host-gateway"]`.
- **AI features say the model is unavailable.** No key, a wrong key, or a model name your endpoint does not serve.
  After changing `.env`: `docker compose up -d` (recreates the containers with the new values), then
  `./scripts/start-demo.sh` to re-run ingest and the semantic compilation. In the chat box, keep the model picker on
  its default: its other entries are for the owner's Claude CLI proxy.
- **Chat cannot find tables.** The catalog embeddings were made without (or with a different) embedding model. Fix
  the `EMBED_*` settings and run `./scripts/start-demo.sh` again (it re-ingests both databases).
- **Prediction seed stopped.** The rest of the demo works; run the script again. Logs: `docker compose logs auto-ontology`.

## Local Python (not supported)

Docker is the supported way. For a local backend run, `requirements.txt` pins the backend dependencies from
`uv.lock` (Python 3.12): `pip install -r requirements.txt && pip install --no-deps -e .`, or `uv sync`. You still
need Postgres with pgvector and the frontend (`frontend/`, pnpm).

## Documentation

- **[Agent Harness V3.1 — technical upgrade plan](docs/architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md)** — existing vs planned, component contracts, module access, Work, evaluation, migration and code locations
- **[Current roadmap](ROADMAP.md)** — Variance Engine first, then Predictive and FP&A Forecasting, with security and Company Brain in parallel
- **[V3 Harness journeys and test plan](docs/architecture/CHIEF_OF_STAFF_HARNESS_V3_EXPERIENCE_AND_ROADMAP.md)** / **[Evals](docs/architecture/CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md)** — ten journeys, artifact lifecycle and release gates
- **[Company Brain + modules + roles](docs/architecture/COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md)** — certified business truth and scoped access
- **[Nine FP&A Workspaces](docs/product/BUDGETING_FPA_WORKSPACE_BLUEPRINT_V3.md)** — screenshot-grounded finance stage/gate design

- [docs/QUICKSTART.md](docs/QUICKSTART.md) — the steps above in detail, model options, accounts, resets
- [docs/HANDOVER_DATA.md](docs/HANDOVER_DATA.md) — where the data lives, handing it over as an exact copy, rebuilding it from code
- [docs/TENANTS_AND_PACKS.md](docs/TENANTS_AND_PACKS.md) — organisations, dashboard packs, your own dashboards, export and weekly reports, the Azirra data
- [docs/PREDICTIVE_INTELLIGENCE.md](docs/PREDICTIVE_INTELLIGENCE.md) — prediction pipeline, governance, screens
- [docs/ECL_NARRATOR.md](docs/ECL_NARRATOR.md) — the bank's credit-risk workspace
- [docs/fpa/](docs/fpa/) — Budgeting & FP&A: spec v2.0, design, run and verify, feature matrix, licence register
- [docs/work/](docs/work/) — the Work platform and Human Cockpit: spec, decisions, status
- [docs/metrics/README.md](docs/metrics/README.md) — the metric registry, compiler and conflict report
- [docs/harness/](docs/harness/) — the capability gateway, the Chief of Staff (formerly Sidekick) and document search (RAG)
- [docs/review/](docs/review/) — the 11 Nov 2026 product review, the roadmap and specs, and the status per phase
- [docs/MODULE_STRUCTURE.md](docs/MODULE_STRUCTURE.md) — what a module folder holds
- [docs/connections.md](docs/connections.md), [docs/authentication.md](docs/authentication.md), [docs/mcp.md](docs/mcp.md), [docs/conversation-api.md](docs/conversation-api.md), [docs/openapi/](docs/openapi/) — upstream platform docs
- [DEPLOYMENT.md](DEPLOYMENT.md), [helm/](helm/) — upstream deployment notes (not adapted for this demo)

## Attribution and licence

This project is a fork of **[NVIDIA Auto-Ontology](https://github.com/NVIDIA/auto-ontology)**, an open library that
builds an ontology / context layer from enterprise metadata and exposes it to agents through MCP, CLI and API. The
catalog, ingestion, semantic layer, text-to-SQL agent, connectors and MCP server come from it; the multi-tenant BI
product, dashboard packs, reports, Predictive Intelligence, Budgeting & FP&A, the Work platform and the demo
organisations were added in this fork.
It is not an NVIDIA product and is not endorsed by NVIDIA.

Licensed under the [Apache License, Version 2.0](LICENSE), like the upstream project; the upstream copyright notices
and SPDX headers are kept. Third-party components: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and
[CONTAINER_THIRD_PARTY_NOTICES.md](CONTAINER_THIRD_PARTY_NOTICES.md). Security reports: [SECURITY.md](SECURITY.md).
