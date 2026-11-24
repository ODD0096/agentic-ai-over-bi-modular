#!/usr/bin/env bash
# The API from this checkout, with reload, as its own container on the Docker stack's network (so the stored
# connections that name `postgres` resolve), independent of whatever build the shared `auto-ontology` container runs.
# The code is mounted read-only; changes reload in seconds. Usage: scripts/dev-api.sh [port]   (default 3011)
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
port="${1:-3011}"
docker rm -f cockpit-dev-api >/dev/null 2>&1 || true
exec docker run --rm --name cockpit-dev-api --network auto-ontology_default --memory 3g \
  --env-file "$root/.env" -e POSTGRES_HOST=postgres -e POSTGRES_PORT=5432 -e PYTHONDONTWRITEBYTECODE=1 -e AI_REFRESH=0 \
  -e INGESTION_SERVICE_URL=http://ingestion-service:3002 -e AUTOML_URL=http://automl:8080 \
  -v "$root/auto_ontology:/app/auto_ontology:ro" -v "$root/modules:/app/modules:ro" -v "$root/alembic:/app/alembic:ro" -v "$root/alembic.ini:/app/alembic.ini:ro" -v auto-ontology_predict_data:/data/predict \
  -p "127.0.0.1:$port:3001" -w /app --entrypoint /opt/venv/bin/python auto-ontology:latest \
  -m uvicorn auto_ontology.server.__main__:create_app --factory --host 0.0.0.0 --port 3001
# no --reload: the file watcher kept restarting the worker mid-start on this bind mount (19 Nov 2026); after a backend
# change run `docker restart cockpit-dev-api` (a few seconds)
