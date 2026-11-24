# Budgeting & FP&A — run and verify

Build of the owner's spec v2.0 (`docs/fpa/BUDGETING_FPA_SPEC_v2.md`), branch `feat/budgeting-fpa`. Design and decisions:
`docs/fpa/DESIGN.md`. What exists vs what was new: `docs/fpa/_existing_to_new_contract_map.md`. Status per feature with
proof: `docs/fpa/FEATURE_IMPLEMENTATION_MATRIX.md`.

Everything below runs on the local Docker stack (Colima). Commands are run from the repository root
(`~/tools/auto-ontology`). Never connect a generator or a test to `localhost:5432` on the host — that is the person's
own PostgreSQL; the stack's database is the `postgres` container.

## 1. What gets set up

| Piece | Where | How |
|---|---|---|
| Two fictional demo organisations | `auto_ontology/server/tenancy.py` (`SEED`: `cedarline_group`, `qarnet_energy_group`) | created on API start |
| Their warehouses (ERP-style GL, balances, PR/PO/GR/invoices, HR, treasury, market series) | databases `cedarline_group`, `qarnet_energy_group` | `modules/budgeting_fpa/data/fixtures/generate.py --load --reset` |
| A read-only login role per warehouse (`ro_cedarline_group`, `ro_qarnet_energy_group`) | `.env` → `AO_WAREHOUSE_RO_DSN_<DB>` | `scripts/fpa_readonly_roles.sh` |
| Bindings of each warehouse onto the module contract | `modules/budgeting_fpa/data/bindings/<tenant>.yaml` | files |
| Accounts, organisations, connections, FP&A store, templates, demo workspaces | platform databases | `scripts/fpa_demo_setup.py` |
| The shared demo password of the FP&A people | `.env` → `FPA_DEMO_PASSWORD` (generated, local only) | added once; never printed |

## 2. Set up from scratch

```bash
# 1. the API and the web app with this branch's code
DOCKER_BUILDKIT=1 docker compose up -d --build --no-deps auto-ontology auto-ontology-frontend
# 2. the two warehouses (inside the backend container; credentials stay in its environment)
docker compose exec -T -e DEMO_PG_HOST=postgres auto-ontology python - --load --reset < modules/budgeting_fpa/data/fixtures/generate.py
# 3. a read-only login role per warehouse (secrets generated into .env, names printed only), then restart the API
sh scripts/fpa_readonly_roles.sh
docker compose up -d --no-deps --force-recreate auto-ontology
# 4. accounts, connections, store, templates, and the demo workspaces taken through their real gates
docker compose exec -T auto-ontology python - < scripts/fpa_demo_setup.py
```

Step 3 must be re-run after every `--reset` of step 2 (the reset recreates the schemas and their grants). Step 4 is
idempotent. It calls the running API as the people who own each step: forms are submitted, gates decided
with a rationale, and the **final agent review after each gate is run by the server's worker with the configured model
(the local Claude CLI proxy)** — so it takes a few minutes and needs the proxy running. Where a review raises a
business finding the script lets the FP&A Head accept or override it with a reason, as a person would; a hard control
is never overridden.

Where the demo stands afterwards:

| Organisation | Workspace | Template | Now at |
|---|---|---|---|
| Cedarline | FY2027 budget | W01 (6 stages) | Challenge & revise (G1–G3 passed; G3 after an FP&A Head override of the reconciliation finding) |
| Cedarline | Q4 rolling forecast | W02 (5) | Compare baselines & models |
| Cedarline | Distribution driver staffing | W06 (4) | Plan cost & staffing |
| Cedarline | Distribution centre automation | W05 (5) | Business case — blocked: benefit evidence missing |
| Qarnet | FY2027 budget | W01 | Challenge & revise |
| Qarnet | R5 rolling forecast | W02 | Compare baselines & models |
| Qarnet | Refinery turnaround 2027 | W05 | Business case |

## 3. Sign in

Open <http://localhost:3000>, Quick sign-in (local demo only; `QUICK_LOGIN=1`):

* Cedarline Group (fictional): IT administrator · Daan Kuipers (Head of FP&A) · Mei Tan (FP&A analyst) · Tom Bakker
  (controller) · Jonas Peeters (budget owner Retail) · Lina Haddad (HR) · Ruben de Wit (project owner).
* Qarnet Energy Group (fictional): IT administrator · Hessa Al Mansoori (Head of FP&A) · Priya Raman (FP&A analyst) ·
  Omar Farouk (controller).

## 4. What to look at

| Where | What it shows |
|---|---|
| Dashboards | the **Dashboard Overview** first: one tile per dashboard you may see, arrows ← → and the tab strip |
| Dashboards → Planning | Budget · Forecast · Scenarios · Workforce · Drivers |
| Dashboards → Budget Control | available budget per code, PR → PO → GR → invoice lineage, transfer request |
| Dashboards → Actuals & Variance | actual vs budget vs last year, the EBITDA bridge, material variance cases with the Analyse pop-up |
| Dashboards → Peer Benchmarking | SEC-filed peers (not reviewed until a person reviews them) and the separate synthetic set |
| Projects | workspace cards with their stage line and gate marks; **+ New project** opens the wizard; **Workflows** the catalogue |
| a workspace | stages, version controls, the final agent reviews (drawer), the Head's actions |
| Home | FP&A prioritization, variance distribution, unit in focus, insight cards, the Head's approval queue |
| Admin → FP&A settings | module checks and switch, typed settings versions, data scopes |

## 5. Tests

```bash
# engine (statements, cash pool, scenarios, sensitivity, Monte Carlo, optimiser, formula, budget, workforce)
docker run --rm -u root -v "$PWD":/app -w /app --entrypoint sh auto-ontology:latest -c "/opt/venv/bin/python -m ensurepip >/dev/null 2>&1; /opt/venv/bin/python -m pip -q install pytest pytest-timeout >/dev/null 2>&1; /opt/venv/bin/python -m pytest -q -p no:cacheprovider modules/budgeting_fpa/engine/tests modules/budgeting_fpa/peers/tests modules/budgeting_fpa/tests/test_data_contract.py"
# platform: Work (incl. the post-gate review and the Head) and FP&A against the Cedarline warehouse
docker run --rm -u root --network auto-ontology_default --env-file .env -e POSTGRES_HOST=postgres -e WORK_RUNTIME_WORKER=0 -v "$PWD":/app -w /app --entrypoint sh auto-ontology:latest -c "/opt/venv/bin/python -m ensurepip >/dev/null 2>&1; /opt/venv/bin/python -m pip -q install pytest pytest-timeout >/dev/null 2>&1; /opt/venv/bin/python -m pytest -q -p no:cacheprovider auto_ontology/server/work/tests modules/budgeting_fpa/tests"
# the whole backend suite (regression)
docker run --rm -u root --network auto-ontology_default --env-file .env -e POSTGRES_HOST=postgres -e WORK_RUNTIME_WORKER=0 -v "$PWD":/app -w /app --entrypoint sh auto-ontology:latest .parity/runtests.sh
# web app
cd frontend && pnpm exec tsc --noEmit -p . && pnpm exec eslint components/fpa components/work app/dashboards app/admin/fpa
```

## 6. Inspect a gate

* In a workspace, **Open review** on a gate: version reviewed (artifact, content hash), the deterministic controls with
  PASS/FAIL and which are hard, the agent's findings (each citing its evidence), unsupported claims (kept, not counted),
  the policy and prompt versions and the run trace.
* In the database (read-only): `gate_review_request`, `gate_review` and `gate_resolution` in `platform_store`; the
  hash-chained ledger in `work_event` (`event_type` `gate_review_requested`, `gate_reviewed`, `gate_resolution`).

## 7. Cockpit demo

The Cockpit (Work → Cockpit, or `/home?cockpit=<item id>`) for every quick sign-in account: open work with a decision
package the platform's `work_preparer` agent prepared. Run it after `scripts/demo_setup.py` and
`scripts/fpa_demo_setup.py`, against the running stack:

```bash
docker run --rm -u root --network auto-ontology_default --env-file .env -e POSTGRES_HOST=postgres \
  -e PYTHONPATH=/app -v "$PWD":/app -w /app --entrypoint python auto-ontology:latest scripts/cockpit_demo_setup.py
```

It is idempotent (processes, workspaces and items are found by title; decisions replay by idempotency key) and ends
with a report per person: queue size, first item, and per item the package status, verified and not verified facts,
unknowns and options (`*` = recommended). It works through the API as the people involved: it starts processes from the
published templates (Sahra's ECL exception review is adopted and published by the bank administrator first, and the
bank's Work roles granted), submits forms, decides earlier steps with a rationale, asks the agent to prepare each item
for its owner and links the best matching documents the owner may read. Every fact is checked by the strict grounding
check against the evidence rows it cites; a fact it cannot verify is kept and marked "not in its sources" — and then
the evidence gate refuses the decision until the agent prepares again or evidence is added (that is shown, not hidden).
The agent's answers vary run to run, so which items carry an unverified fact varies.

| Account | What the Cockpit shows |
|---|---|
| Sahra admin (also risk manager, seeded: the bank has one administrator and nobody grants their own role) | decisions *Decide the remediation route* on GCC corporate term loans, GCC project finance and the corporate term loan concentration overlay |
| Rania Aziz (risk manager, credit risk analyst) | decisions on SME working capital and credit cards; the form *Add the requested analysis* (North Africa personal loans, sent for more analysis) |
| Faisal Al Rashid (CFO) | approvals *Approve the remediation route* (GCC trade finance: remediate; residential mortgages: no action) |
| Leena Haddad (operations manager) | decisions *Decide the remediation* (gas plant 2 inlet compressor, East Gas Plant flaring) |
| Hala Nasser (CFO) | approvals *Approve the cost above operations' authority* (C-202, C-301; the requester's estimates are above the 250,000 USD limit) |
| Maya Fares (maintenance engineer) | the form *Record the inspection* (C-201) and an investigation of the deferred preventive work orders |
| Azirra admin | an investigation and an evidence request from the operations manager (an administrator decides nothing without a business role, spec §2.2; a manual item has no routes, so no options) |
| Daan Kuipers / Hessa Al Mansoori (Head of FP&A) | the gate *models* of a forecast cycle, and an investigation of the budget gap |
| Mei Tan / Priya Raman (FP&A analyst) | the gate *cutoff* of a forecast cycle, next to their open FP&A forms |
| Tom Bakker / Omar Farouk (controller) | the gate *close* of a monthly reporting workspace, next to their rework tasks |
| Jonas Peeters, Lina Haddad, Ruben de Wit | investigations and evidence requests from the controller; Lina also the positions form of a workforce plan, Ruben the business case of the Line 4 retrofit |
| Cedarline / Qarnet IT administrator | an investigation and an evidence request from the controller; their packages say *needs evidence* (an IT administrator has no FP&A data scope, so the agent, reading with their access, finds no figures — the correct answer, not a gap filled) |

The Sahra administrator's legacy *E2E: Stage 3 in the GCC…* agent tasks stay (read-only, run in Tasks); the demo
items rank above them (a decision waiting, priority, due date, AI prepared). Check one person through the API with
`GET /api/home/overview` (insights, priorities) and `GET /api/work/items/<id>/decision-package` (claims, options).

## 8. Limitations (honest)

See the matrix for the full list. In short: no live ERP/HR/treasury connectors (the warehouses are generated, labelled
synthetic); peer facts are real SEC XBRL facts for nine US issuers but **not reviewed** until a person does it in the
app, and there is no ESEF/PDF/MENA extraction; no calendar or holiday connector (deadlines use working days); no
Arabic management pack; the AI extra-task suggestions of the wizard are not built (owners are suggested by rules on
role grants, scopes, BU ownership and workload, with their evidence).
