#!/bin/sh
# Read-only login roles for tenant warehouses, by default the two Budgeting & FP&A demo warehouses (cedarline_group,
# qarnet_energy_group); pass database names to provision others (e.g. the six corvane_* databases), the same way every
# other warehouse is read: scripts/provision_readonly_roles.sql, and AO_WAREHOUSE_RO_DSN_<DB> in .env so the
# app never reads a tenant warehouse as the database superuser. Prints names only, never a secret.
#
# Re-run after `generate.py --load --reset` (the reset recreates the schemas, so their USAGE grants are new): an
# existing role keeps its password from .env; a missing one gets a generated secret. Restart the API afterwards:
#   docker compose up -d --no-deps --force-recreate auto-ontology
#   scripts/fpa_readonly_roles.sh [database ...]        ENV_FILE=<path> to write another checkout's .env
set -eu
cd "$(dirname "$0")/.."
ENV_FILE="${ENV_FILE:-.env}"
[ -z "$(tail -c1 "$ENV_FILE")" ] || echo >> "$ENV_FILE"
[ "$#" -gt 0 ] || set -- cedarline_group qarnet_energy_group
for db in "$@"; do
  var="AO_WAREHOUSE_RO_DSN_$(printf '%s' "$db" | tr '[:lower:]' '[:upper:]' | sed 's/[^A-Z0-9]/_/g')"
  if grep -q "^$var=" "$ENV_FILE"; then
    pw=$(grep "^$var=" "$ENV_FILE" | head -1 | sed -E 's#^[^=]+=postgresql://[^:]+:([^@]+)@.*#\1#')
    new=0
  else
    pw=$(openssl rand -hex 24)
    new=1
  fi
  docker exec -i postgres psql -U postgres -d "$db" -q -v ON_ERROR_STOP=1 -v ro_role="ro_$db" -v ro_password="$pw" \
    -v owner_role=postgres -f - < scripts/provision_readonly_roles.sql > /dev/null
  if [ "$new" = 1 ]; then
    printf '%s=postgresql://ro_%s:%s@postgres:5432/%s\n' "$var" "$db" "$pw" "$db" >> "$ENV_FILE"
    echo "$var: role ro_$db provisioned and written to $ENV_FILE"
  else
    echo "$var: role ro_$db re-granted (password unchanged)"
  fi
done
