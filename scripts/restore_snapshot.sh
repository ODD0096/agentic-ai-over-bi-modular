#!/usr/bin/env bash
# Restore every database in data_snapshot/pg/ into the docker compose Postgres, replacing what is there.
# This brings over all organisations (Qarnet, Cedarline, Nerava, Azirra, Sahra, MENA ECL...), the accounts,
# ontologies, projects and the platform store, as they were when the snapshot was taken.
#
#   docker compose up -d postgres && scripts/restore_snapshot.sh && docker compose restart auto-ontology ingestion-service
set -euo pipefail
cd "$(dirname "$0")/.."
P=$(docker compose ps -q postgres)
[ -n "$P" ] || { echo "Start postgres first: docker compose up -d postgres"; exit 1; }
for f in data_snapshot/pg/*.dump; do
  db=$(basename "$f" .dump)
  echo "restoring $db"
  docker exec "$P" psql -U postgres -qc "DROP DATABASE IF EXISTS \"$db\" WITH (FORCE)"
  docker exec "$P" psql -U postgres -qc "CREATE DATABASE \"$db\""
  docker exec -i "$P" pg_restore -U postgres -d "$db" --no-owner --exit-on-error < "$f"
done
echo "done: restart the backend (docker compose restart auto-ontology ingestion-service)"
