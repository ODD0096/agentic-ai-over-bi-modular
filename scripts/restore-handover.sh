#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
# Start Frontier Finance with a handed-over copy of the data (made by ./scripts/make-handover.sh): the same
# organisations, accounts, dashboards, approved models and forecasts, ready to use. One command, in a clone of the
# repository at the commit in the folder's COMMIT file:
#
#   ./scripts/restore-handover.sh /path/to/handover-data            a machine without the app's data
#   ./scripts/restore-handover.sh /path/to/handover-data --replace  REPLACE the data this machine already has
#
# Needs Docker (Desktop or Engine + Compose v2) with at least 8 GB of memory, about 15 GB of disk and the ports
# 3000 / 3001 / 3002 / 5432 (or POSTGRES_PORT in the folder's env). The first start builds the images (10-20 minutes).
set -euo pipefail

cd "$(dirname "$0")/.."
DIR=${1:-}
REPLACE=0
[[ "${2:-}" == "--replace" || "${1:-}" == "--replace" ]] && REPLACE=1
[[ "$DIR" == "--replace" ]] && DIR=${2:-}
IMG=pgvector/pgvector:pg17
VOLUMES=(auto-ontology_postgres_data auto-ontology_predict_data auto-ontology_mlflow_data)

step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[33mWARNING: %s\033[0m\n' "$*" >&2; }
die() { printf '\033[31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

[[ -n "$DIR" && -d "$DIR" ]] || die "usage: ./scripts/restore-handover.sh /path/to/handover-data [--replace]"
DIR=$(cd "$DIR" && pwd)
for f in postgres.sql.gz predict_data.tgz env; do [[ -f "$DIR/$f" ]] || die "$DIR/$f is missing: is this a handover folder?"; done

command -v docker >/dev/null || die "docker is not installed (https://docs.docker.com/get-docker/)"
docker info >/dev/null 2>&1 || die "Docker is not running: start Docker Desktop (or Colima) and try again"
docker compose version >/dev/null 2>&1 || die "Docker Compose v2 is missing ('docker compose ...')"
MEM=$(docker info --format '{{.MemTotal}}' 2>/dev/null || echo 0)
if (( MEM > 0 && MEM < 7500000000 )); then
  warn "Docker has $((MEM / 1000000000)) GB of memory; the app needs about 8 GB (Docker Desktop -> Settings -> Resources;"
  warn "Colima: colima stop && colima start --memory 10). With less, containers get killed (exit 137)."
fi

if [[ -f "$DIR/COMMIT" ]]; then
  want=$(cat "$DIR/COMMIT"); have=$(git rev-parse HEAD 2>/dev/null || echo unknown)
  if [[ "$want" != "$have" ]]; then
    warn "the data belongs to commit ${want:0:8}, this checkout is ${have:0:8}."
    warn "If anything looks wrong: git checkout $want, then run this again with --replace."
  fi
fi

step "Checking this machine"
existing=()
for v in "${VOLUMES[@]}"; do docker volume inspect "$v" >/dev/null 2>&1 && existing+=("$v"); done
if (( ${#existing[@]} )); then
  if [[ $REPLACE == 0 ]]; then
    die "this machine already has the app's data (${existing[*]}). To replace it with the handover, run again with --replace (the current data is deleted)."
  fi
  warn "replacing the existing data: stopping the stack and deleting ${existing[*]}"
  docker compose down --remove-orphans
  docker volume rm "${existing[@]}" >/dev/null
fi

step "Settings: the folder's env becomes .env"
if [[ -f .env ]]; then cp .env ".env.before-handover.$(date +%Y%m%d%H%M%S)"; echo "  kept the old one as .env.before-handover.*"; fi
cp "$DIR/env" .env && chmod 600 .env
PGPORT=$(grep -E '^POSTGRES_PORT=' .env | tail -n1 | cut -d= -f2-); PGPORT=${PGPORT:-5432}
if command -v lsof >/dev/null && lsof -nP -iTCP:"$PGPORT" -sTCP:LISTEN >/dev/null 2>&1; then
  die "port $PGPORT is in use (a local Postgres?). Set POSTGRES_PORT=55432 in .env and run again with --replace."
fi

wait_healthy() {  # wait_healthy <container> [tries]
  for i in $(seq 1 "${2:-120}"); do
    st=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$1" 2>/dev/null || echo missing)
    [[ "$st" == healthy ]] && { echo "  $1: healthy"; return 0; }
    sleep 5
  done
  die "$1 is not healthy ($st). Look at: docker compose logs $1"
}

step "Database: starting Postgres and loading every database (a few minutes)"
docker compose up -d postgres
wait_healthy postgres 60
LOG=$(mktemp -t handover-restore.XXXXXX)
gunzip -c "$DIR/postgres.sql.gz" | docker exec -i postgres sh -c 'psql -U "$POSTGRES_USER" -d postgres -q -o /dev/null' >"$LOG" 2>&1 || true
# a cluster dump recreates the roles and databases it was made with; the role it connects as and the database it is
# connected to already exist, which is expected
bad=$(grep -E '^(psql:.*)?ERROR' "$LOG" | grep -v -E 'role "[^"]+" already exists|cannot be dropped|current user cannot be dropped|database "postgres" already exists|cannot drop the currently open database' || true)
if [[ -n "$bad" ]]; then
  warn "the restore reported errors (full log: $LOG):"; echo "$bad" | head -n 10 >&2
else
  echo "  loaded (log: $LOG)"
fi
dbs=$(docker exec postgres sh -c 'psql -U "$POSTGRES_USER" -Atc "SELECT count(*) FROM pg_database WHERE NOT datistemplate"')
runs=$(docker exec postgres sh -c 'psql -U "$POSTGRES_USER" -d platform_store -Atc "SELECT count(DISTINCT forecast_run_id) FROM approved_forecasts"' 2>/dev/null || echo 0)
echo "  $dbs databases; $runs approved forecast runs"
(( dbs > 10 )) || die "the databases did not load; see $LOG"

step "Model files and experiment tracking"
for v in predict mlflow; do
  [[ -f "$DIR/${v}_data.tgz" ]] || { warn "${v}_data.tgz is missing: skipped"; continue; }
  docker volume create "auto-ontology_${v}_data" >/dev/null
  docker run --rm -v "auto-ontology_${v}_data:/data" -v "$DIR:/in:ro" --entrypoint tar "$IMG" xzf "/in/${v}_data.tgz" -C /data
  echo "  auto-ontology_${v}_data restored"
done

step "Building and starting the app (the first build takes 10-20 minutes)"
docker compose up -d --build
for svc in auto-ontology auto-ontology-frontend; do wait_healthy "$svc"; done

APP=$(grep -E '^APP_URL=' .env | tail -n1 | cut -d= -f2-); APP=${APP:-http://localhost:3000}
step "Ready: $APP"
cat <<EOF
  Sign in on the login page with Quick sign-in (the organisations' demo people; local only). The passwords are the
  *_PASSWORD values in .env (FPA_DEMO_PASSWORD for Cedarline, Qarnet and Corvane). The FP&A cockpit is Corvane
  Energy Group: Dashboards -> Forecast & Outlook, Scenario Planning, Performance & Variance.

  Do not run ./scripts/start-demo.sh --fresh or ./scripts/reset-demo.sh: both regenerate or delete this data.
  Stop and start later with ./scripts/stop-demo.sh and docker compose up -d.
EOF
if grep -qE '^(DEFAULT_MODELS|REASONING)_ENDPOINT=.*host\.docker\.internal:8787' .env &&
   ! (command -v lsof >/dev/null && lsof -nP -iTCP:8787 -sTCP:LISTEN >/dev/null 2>&1); then
  warn "The AI features (chat, AI insights, the scenario agent) point at a local model proxy on port 8787 that this"
  warn "machine does not run. Everything else works. For the AI: run that proxy, or put your own model settings in"
  warn ".env (README -> 'What needs a model'), then docker compose up -d."
fi
