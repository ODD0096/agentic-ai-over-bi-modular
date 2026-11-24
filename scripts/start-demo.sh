#!/usr/bin/env bash
# Start the "Agentic AI over BI" demo on this machine with Docker Compose. Idempotent: run it again any time.
#
#   ./scripts/start-demo.sh            build, start, create the demo data once, accounts, catalog, predictions
#   ./scripts/start-demo.sh --fresh    the same, but regenerate both demo databases and re-seed the predictions
#
# Needs: Docker (Desktop) with Compose v2, about 8 GB of memory for Docker, and ports 3000, 3001, 3002, 5050, 1234
# and POSTGRES_PORT (default 5432) free on 127.0.0.1. See README.md.
set -euo pipefail

cd "$(dirname "$0")/.."
FRESH=0
if [[ "${1:-}" == "--fresh" ]]; then FRESH=1; fi

step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[33mWARNING: %s\033[0m\n' "$*" >&2; }
die() { printf '\033[31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

# ------------------------------------------------------------------ prerequisites
command -v docker >/dev/null || die "docker is not installed (https://docs.docker.com/get-docker/)"
docker info >/dev/null 2>&1 || die "Docker is not running: start Docker Desktop and try again"
docker compose version >/dev/null 2>&1 || die "Docker Compose v2 is missing ('docker compose ...')"

# ------------------------------------------------------------------ .env
rand() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c "${1:-24}" || true; }
getv() { grep -E "^$1=" .env | tail -n1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//' || true; }
setv() {  # setv NAME VALUE: replace the line, or append it
  local tmp; tmp=$(mktemp)
  if grep -qE "^$1=" .env; then
    awk -v k="$1" -v v="$2" 'BEGIN{FS=OFS="="} $1==k {print k "=" v; next} {print}' .env >"$tmp" && cat "$tmp" >.env
  else
    printf '%s=%s\n' "$1" "$2" >>.env
  fi
  rm -f "$tmp"
}

if [[ ! -f .env ]]; then
  step "Creating .env from .env.example"
  cp .env.example .env
fi
for v in POSTGRES_PASSWORD PGADMIN_PASSWORD AUTO_ONTOLOGY_ADMIN_PASSWORD AZIRRA_DEMO_ADMIN_PASSWORD AZIRRA_OWNER_PASSWORD \
         AZIRRA_VALIDATOR_PASSWORD AZIRRA_APPROVER_PASSWORD SAHRA_VALIDATOR_PASSWORD SAHRA_APPROVER_PASSWORD; do
  if [[ -z "$(getv "$v")" ]]; then setv "$v" "$(rand 20)"; echo "  generated $v"; fi
done
if [[ -z "$(getv AUTH_SECRET)" ]]; then setv AUTH_SECRET "$(rand 48)"; echo "  generated AUTH_SECRET"; fi
if [[ -z "$(getv CONNECTION_STRINGS)" ]]; then
  PGU=$(getv POSTGRES_USER); PGU=${PGU:-postgres}; PGP=$(getv POSTGRES_PASSWORD)
  setv CONNECTION_STRINGS "postgresql://${PGU}:${PGP}@postgres:5432/mena_ecl,postgresql://${PGU}:${PGP}@postgres:5432/demo_mena_energy_001,postgresql://${PGU}:${PGP}@postgres:5432/azirra_sap_s4hana,postgresql://${PGU}:${PGP}@postgres:5432/azirra_scada_historian,postgresql://${PGU}:${PGP}@postgres:5432/azirra_maximo_eam,postgresql://${PGU}:${PGP}@postgres:5432/azirra_hse_env,postgresql://${PGU}:${PGP}@postgres:5432/azirra_commercial"
  echo "  set CONNECTION_STRINGS (the demo databases)"
fi

KEY=$(getv REASONING_API_KEY); if [[ -z "$KEY" ]]; then KEY=$(getv DEFAULT_MODELS_API_KEY); fi
HAS_LLM=0
if [[ -n "$KEY" && "$KEY" != *your-api-key* ]]; then HAS_LLM=1; fi
CS=$(getv CONNECTION_STRINGS)
if [[ -n "$CS" && "$CS" != *azirra_sap_s4hana* ]]; then
  PREFIX=${CS##*,}; PREFIX=${PREFIX%/*}
  setv CONNECTION_STRINGS "$CS,$PREFIX/azirra_sap_s4hana,$PREFIX/azirra_scada_historian,$PREFIX/azirra_maximo_eam,$PREFIX/azirra_hse_env,$PREFIX/azirra_commercial"
  echo "  added Azirra's source-system databases to CONNECTION_STRINGS"
fi
if [[ $HAS_LLM == 0 ]]; then
  warn "No model API key in .env (REASONING_API_KEY / DEFAULT_MODELS_API_KEY). Dashboards, export, reports and the"
  warn "prediction statistics will work; the AI chat, discovery, AI tiles and AI insights will not. See README.md."
fi

PGPORT=$(getv POSTGRES_PORT); PGPORT=${PGPORT:-5432}
if (command -v lsof >/dev/null && lsof -nP -iTCP:"$PGPORT" -sTCP:LISTEN >/dev/null 2>&1) && \
   ! docker compose ps --status running postgres 2>/dev/null | grep -q postgres; then
  die "Port $PGPORT is in use (a local Postgres?). Set POSTGRES_PORT=55432 in .env (the app itself is unaffected) and run again."
fi

dc() { docker compose "$@"; }
psql_c() { dc exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -At "$@"' psql "$@"; }

# ------------------------------------------------------------------ build and start
step "Building and starting the containers (the first build takes 10-20 minutes)"
dc up -d --build

step "Waiting for the services to be healthy"
for svc in postgres auto-ontology auto-ontology-frontend; do
  for i in $(seq 1 120); do
    st=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$svc" 2>/dev/null || echo missing)
    if [[ "$st" == healthy ]]; then break; fi
    if [[ $i == 120 ]]; then die "$svc is not healthy ($st). Look at: docker compose logs $svc"; fi
    sleep 5
  done
  echo "  $svc: healthy"
done

# ------------------------------------------------------------------ demo data
step "Demo data: Sahra Gulf Bank (fictional bank, database mena_ecl)"
if [[ $FRESH == 1 ]]; then
  psql_c -d postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='mena_ecl' AND pid<>pg_backend_pid()" >/dev/null
  psql_c -d postgres -c "DROP DATABASE IF EXISTS mena_ecl" >/dev/null
fi
if [[ -z "$(psql_c -d postgres -c "SELECT 1 FROM pg_database WHERE datname='mena_ecl'")" ]]; then
  psql_c -d postgres -c "CREATE DATABASE mena_ecl" >/dev/null
fi
if [[ -z "$(psql_c -d mena_ecl -c "SELECT 1 FROM information_schema.tables WHERE table_name='ecl_snapshot'")" ]]; then
  # generate inside the backend image (no Python needed on the host), load through the Postgres container
  dc exec -T auto-ontology python - /tmp < dev_tools/gen_mena_ecl.py
  dc exec -T auto-ontology cat /tmp/mena_ecl.sql | psql_c -d mena_ecl -q >/dev/null
  # extend the month-ends Jul 2025 - Jun 2026 to Nov 2026
  dc exec -T auto-ontology sh -c 'cat > /tmp/extend_mena_ecl.py' < dev_tools/extend_mena_ecl.py
  psql_c -d mena_ecl -F, -c "SELECT s.snapshot_date, s.account_id, s.outstanding_balance, s.ifrs9_stage, s.pd_12m, s.lgd, a.product_id, a.credit_limit
      FROM ecl_snapshot s JOIN account a USING (account_id)
      WHERE s.snapshot_date = (SELECT max(snapshot_date) FROM ecl_snapshot) ORDER BY s.account_id" \
    | dc exec -T auto-ontology python /tmp/extend_mena_ecl.py --until 2026-11-30 | psql_c -d mena_ecl -q >/dev/null
  echo "  mena_ecl: $(psql_c -d mena_ecl -c 'SELECT count(*) FROM ecl_snapshot') snapshot rows"
else
  echo "  mena_ecl: already there (use --fresh to regenerate)"
fi

step "Demo data: Azirra Basin Energy (synthetic oil and gas, database demo_mena_energy_001)"
if [[ $FRESH == 1 || -z "$(psql_c -d postgres -c "SELECT 1 FROM pg_database WHERE datname='demo_mena_energy_001'")" ]]; then
  dc exec -T -e DEMO_PG_HOST=postgres -e DEMO_PG_PORT=5432 auto-ontology python - --profile medium --reset < dev_tools/gen_azirra_energy.py | tail -n 1
else
  echo "  demo_mena_energy_001: already there (use --fresh to regenerate)"
fi

step "Azirra's source systems as databases of their own (SAP S/4HANA, SCADA historian, Maximo, HSE, commercial)"
./scripts/split-azirra-sources.sh $([[ $FRESH == 1 ]] && echo --fresh)

# ------------------------------------------------------------------ accounts, organisations, catalog
step "Demo accounts, organisations and catalog"
dc exec -T -e DEMO_HAS_LLM=$HAS_LLM auto-ontology python - < scripts/demo_setup.py

# ------------------------------------------------------------------ predictions
step "Predictive Intelligence demo (Azirra)"
SEEDED=$(psql_c -d platform_store -c "SELECT count(*) FROM pi_spec WHERE tenant_id='demo_mena_energy_001'" 2>/dev/null || echo 0)
if [[ $FRESH == 0 && "${SEEDED:-0}" != 0 ]]; then
  echo "  already seeded ($SEEDED predictions; use --fresh to seed again)"
else
  if [[ $HAS_LLM == 0 ]]; then echo "  no model configured: discovery is skipped and the targets are defined by hand"; fi
  if ! dc exec -T auto-ontology python - < dev_tools/seed_azirra_predict.py; then
    warn "The prediction seed stopped (see above). The rest of the demo works; run ./scripts/start-demo.sh again to retry."
  fi
  dc exec -T auto-ontology python - < dev_tools/seed_azirra_drivers.py || echo "  (the driver demo could not be added; see the output above)"
fi

APP_URL=$(getv APP_URL)
step "Ready: ${APP_URL:-http://localhost:3000}"
echo "  Sign in with 'Quick sign-in' on the login page (QUICK_LOGIN=1), or with an e-mail and password from .env."
echo "  Stop: ./scripts/stop-demo.sh    Wipe everything and start over: ./scripts/reset-demo.sh"
