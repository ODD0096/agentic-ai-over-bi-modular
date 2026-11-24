#!/usr/bin/env bash
# Azirra's source systems as databases of their own, next to its data warehouse (demo_mena_energy_001).
# The warehouse keeps every schema (the dashboards, chat and predictions read it); each source database gets a copy of
# the schemas that system owns, so the Data page shows where the data comes from. Idempotent: a database that already
# has its schemas is left alone (pass --fresh to copy again). Called by start-demo.sh; safe to run on its own.
set -euo pipefail
cd "$(dirname "$0")/.."

FRESH=0; [[ "${1:-}" == "--fresh" ]] && FRESH=1
WAREHOUSE=demo_mena_energy_001
# database: the schemas that system owns in the warehouse
SOURCES=(
  "azirra_sap_s4hana:erp_finance sap_hcm sap_pm sap_pp ops_supply hr_workforce"
  "azirra_scada_historian:petro_scada well_ops utilities"
  "azirra_maximo_eam:eam_maint fleet_ops it_service"
  "azirra_hse_env:hse_portal env_reporting"
  "azirra_commercial:crm_contracts logistics_tms market_context weather_service"
)

pg() { docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -At "$@"' psql "$@"; }

for entry in "${SOURCES[@]}"; do
  db=${entry%%:*}; schemas=${entry#*:}
  if [[ $FRESH == 1 ]]; then
    pg -d postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='$db' AND pid<>pg_backend_pid()" >/dev/null
    pg -d postgres -c "DROP DATABASE IF EXISTS $db" >/dev/null
  fi
  if [[ -z "$(pg -d postgres -c "SELECT 1 FROM pg_database WHERE datname='$db'")" ]]; then
    pg -d postgres -c "CREATE DATABASE $db" >/dev/null
  fi
  first=${schemas%% *}
  if [[ -n "$(pg -d "$db" -c "SELECT 1 FROM information_schema.schemata WHERE schema_name='$first'")" ]]; then
    echo "  $db: already there"
    continue
  fi
  args=""; for s in $schemas; do args="$args -n $s"; done
  docker compose exec -T postgres sh -c "pg_dump -U \"\$POSTGRES_USER\" --no-owner --no-privileges $args $WAREHOUSE | psql -q -v ON_ERROR_STOP=0 -U \"\$POSTGRES_USER\" -d $db 2>&1 | grep -v \"does not exist\" || true" >/dev/null
  echo "  $db: $(pg -d "$db" -c "SELECT count(*) FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog','information_schema')") tables ($schemas)"
done
