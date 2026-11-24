# Handing over the data

The code is in git; the data is not. This page says where the running app keeps its data and the two ways to hand it
over with the repository:

- **A. An exact copy** of everything a person sees today — the warehouses, the catalog and ontology, the accounts,
  the predictions with their approvals and official forecasts, the model files. Use this for a handover.
- **B. A rebuild from code.** Every warehouse is synthetic and generated deterministically, so it can be rebuilt
  from the repository. The governance history (who approved which model, the official runs) is not in code: it only
  travels with A.

Everything is fictional demo data (Azirra Basin Energy, Sahra Gulf Bank, Cedarline, Qarnet, Corvane, Nerava); no real
organisation's or person's data is in it. The copy still contains **secrets** — the generated passwords in `.env`, the
demo accounts' password hashes, the app connections' database passwords — so it is shared privately (a private drive,
an encrypted archive), **never committed to git and never pushed to a public repository**.

## Where the data lives

| What | Where (Docker) | Contents |
|---|---|---|
| Postgres 17 with pgvector | volume `auto-ontology_postgres_data`, container `postgres` | every database below |
| `auto_ontology` | Postgres | the catalog, ontology terms and embeddings, app connections, the accounts and sessions (`frontend.*`) |
| `platform_store` | Postgres | organisations' settings, agents and their runs (`ai_agent_run`), audit trails, Work, the predictions: specifications, experiments, model versions, approvals, deployments, official forecast runs (`pi_*`) |
| the organisations' warehouses | Postgres | `demo_mena_energy_001` (Azirra), `ecl_narrator` and `mena_ecl` (Sahra Gulf Bank), `cedarline_group`, `qarnet_energy_group`, `corvane_energy_group`, `nerava_energy_group`, and their source-system copies (`azirra_*`, `corvane_*`, `qarnet_*`, `cedarline_*`, `nerava_*`, `sahra_*`) |
| `mlflow` | Postgres + volume `auto-ontology_mlflow_data` | experiment tracking (optional; the app runs without it) |
| model files | volume `auto-ontology_predict_data` (`/data/predict` in the backend) | the trained and refitted models per organisation, the FP&A cockpit's driver models (`<tenant>/budgeting_fpa/cockpit/*.pkl` and their `.json` records) |
| settings and secrets | `.env` in the repository folder (git-ignored) | passwords, secrets, model keys, ports |

Throw-away databases made by the test suites (`work_test_*`, `gov_test_*`, `difftest_*`, `p1_metrics_*`) are not
data and are left out.

## A. Hand over an exact copy — the receiver starts working straight away

**On the machine that has the data** (the stack running, in the repository folder):

```bash
./scripts/make-handover.sh            # -> handover-data/  (about 75 MB; git-ignored)
```

It dumps every database and role (without the test suites' throw-away databases), archives the model files and the
experiment tracking, copies `.env` (as `env`), writes the commit the data belongs to (`COMMIT`) and a `README.txt`, and
checks the dump is complete. The archives are made with the stack's own Postgres image (`pgvector/pgvector:pg17`,
which has `tar`), so nothing else is pulled. Hand the folder over privately.

**On the receiving machine** (Docker with 8 GB of memory, git):

```bash
git clone https://github.com/ayoubse/Agentic-AI-over-BI.git && cd Agentic-AI-over-BI
git checkout "$(cat /path/to/handover-data/COMMIT)"
./scripts/restore-handover.sh /path/to/handover-data
```

That one script checks Docker and its memory, refuses to overwrite data the machine already has (`--replace` to
replace it), makes the folder's `env` the `.env` (an existing one is kept as `.env.before-handover.*`), starts
Postgres, loads every database, restores the model files and the experiment tracking, builds and starts the app
(10–20 minutes the first time), waits until it is healthy and prints where to sign in. Then open http://localhost:3000
and use **Quick sign-in**: the same organisations, people, dashboards, approved models and forecasts, ready to use.
The FP&A cockpit is Corvane Energy Group (Dashboards → Forecast & Outlook, Scenario Planning, Performance & Variance).

Do **not** run `./scripts/start-demo.sh --fresh` or `./scripts/reset-demo.sh` afterwards: both regenerate or delete
the data. Stop with `./scripts/stop-demo.sh`, start again with `docker compose up -d`.

**The AI features** (chat, AI insights, the scenario agent) use the model settings in `.env`. The owner's point at a
local model proxy on port 8787 (`host.docker.internal:8787`); on a machine without it the script says so, and
everything else works. For the AI there: run that proxy, or put your own model settings in `.env` (README → "What
needs a model") and `docker compose up -d`.

The same steps by hand, for reference:

```bash
# making the copy
docker exec postgres sh -c 'pg_dumpall -U "$POSTGRES_USER" --clean --if-exists --exclude-database="work_test_*" \
  --exclude-database="gov_test_*" --exclude-database="difftest_*" --exclude-database="p1_metrics_*"' | gzip > handover-data/postgres.sql.gz
docker run --rm -v auto-ontology_predict_data:/data:ro -v "$PWD/handover-data":/out --entrypoint tar pgvector/pgvector:pg17 czf /out/predict_data.tgz -C /data .
docker run --rm -v auto-ontology_mlflow_data:/data:ro -v "$PWD/handover-data":/out --entrypoint tar pgvector/pgvector:pg17 czf /out/mlflow_data.tgz -C /data .
cp .env handover-data/env && git rev-parse HEAD > handover-data/COMMIT
# restoring it (a machine without the app's volumes)
cp /path/to/handover-data/env .env && docker compose up -d postgres
gunzip -c /path/to/handover-data/postgres.sql.gz | docker exec -i postgres sh -c 'psql -U "$POSTGRES_USER" -d postgres -q -o /dev/null'
docker volume create auto-ontology_predict_data
docker run --rm -v auto-ontology_predict_data:/data -v /path/to/handover-data:/in --entrypoint tar pgvector/pgvector:pg17 xzf /in/predict_data.tgz -C /data
docker volume create auto-ontology_mlflow_data
docker run --rm -v auto-ontology_mlflow_data:/data -v /path/to/handover-data:/in --entrypoint tar pgvector/pgvector:pg17 xzf /in/mlflow_data.tgz -C /data
docker compose up -d --build
```

Loading the dump reports two expected errors (the role it connects as and its own database already exist).
Tested on 19 Nov 2026 in a separate, empty Postgres: 38 databases, the same approved forecast runs (Corvane 17,
Azirra 6, Sahra Gulf Bank 1) and accounts (53).

Check it arrived:

```bash
docker exec postgres psql -U postgres -d platform_store -c \
  "SELECT tenant_id, count(DISTINCT forecast_run_id) AS approved_runs FROM approved_forecasts GROUP BY 1"
docker exec postgres psql -U postgres -c "SELECT datname FROM pg_database ORDER BY 1"
```

## B. Rebuild from code

The README's Quick start rebuilds Azirra and Sahra Gulf Bank (`./scripts/start-demo.sh`), and Cedarline and Qarnet
("Budgeting & FP&A and the Work cockpit"). Corvane Energy Group — the FP&A cockpit (Forecast & Outlook, Scenario
Planning, Performance & Variance) — is rebuilt like this, after the stack is up:

```bash
# 1. the warehouse and its five source-system copies: 49 tables, deterministic (seeded); includes the FY27 budget,
#    the scenario presets and the legacy archive back to Jan 2022 that the forecasts train on (predictions and drivers)
set -a && . ./.env && set +a
POSTGRES_HOST=127.0.0.1 POSTGRES_PORT="${POSTGRES_PORT:-5432}" uv run python -m dev_tools.gen_corvane_fpa --reset --split
# 2. the people, the organisation, the app connections and the catalog ingest
docker compose exec -T -e FPA_DEMO_PASSWORD="$FPA_DEMO_PASSWORD" auto-ontology python - < scripts/corvane_app_setup.py
# 3. the ontology certified against the FP&A cockpit contract (after the ingest and the semantic compilation)
docker compose exec -T -e CVN_CONTRACT="$(cat modules/budgeting_fpa/data/contract.cockpit.yaml)" \
  -e CVN_BINDING="$(cat modules/budgeting_fpa/data/bindings/corvane_energy_group.yaml)" \
  auto-ontology python - < dev_tools/corvane_ontology.py
# 4. the cockpit's forecast run (12-month back-tests, the candidates, the driver sensitivity and price cases)
#    and Scenario Planning's twelve-month driver model
docker compose exec -T auto-ontology python -m auto_ontology.server.fpa.cockpit.forecasting --tenant corvane_energy_group
docker compose exec -T auto-ontology python -m auto_ontology.server.fpa.cockpit.forecasting --tenant corvane_energy_group --scenario-only
```

What a rebuild does **not** bring back (only an exact copy does):

- **Corvane's predictions and their governance**: the specifications (Group EBITDA, the three segment EBITDAs, Group
  revenue, Upstream production, Operating costs, Operating cash flow), their experiments, the administrator's approval
  and deployment of the best passing version of each (19 Nov 2026) and the official 12-month forecast runs. On a
  rebuild they are made again in the app: Predictive Intelligence → specify and run the experiments, then Admin →
  Models to approve and deploy (an administrator may approve alone in administrator mode; it is audited as a
  single-administrator decision), then an official run per prediction. Until then Forecast & Outlook shows
  *Awaiting approval*, by design. Since 20 Nov 2026 `dev_tools/corvane_predict_setup.py` does the first part through
  the API (it defines any missing specification, among them Group net income, Capital expenditure, Free cash flow,
  Refinery throughput and Gas plant throughput, and trains every Corvane prediction again); it approves nothing, so
  the approval, deployment and official run stay a person's steps in Admin → Predictive.
- The registry metrics approved in the ontology, the agents' run history and every audit trail.
- Anything a person changed in the app (their own dashboards, Work items, comments, settings).

If the database runs on the host's port 5432 next to a local Postgres, set `POSTGRES_PORT=55432` in `.env` (see the
README's Troubleshooting) and use that port in step 1.

## Memory

The full stack with every organisation needs about 8 GB for Docker. With less, the Linux kernel in the Docker VM kills
containers when memory runs out (`exit 137`). Restoring a copy loads every warehouse at once, so give Docker the memory
first (Docker Desktop → Settings → Resources; Colima: `colima start --memory 10`).
