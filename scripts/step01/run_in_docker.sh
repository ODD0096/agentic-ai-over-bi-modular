#!/usr/bin/env bash
# Run the Step 01 checker inside the Docker network of the demo stack (database host `postgres`), with the app image's
# Python and this checkout mounted read-only except docs/data/evidence. Use it when a local PostgreSQL occupies the
# host port the stack's postgres is mapped to. Read-only against every database (see check.py).
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
network="$(docker inspect postgres --format '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}')"
mkdir -p "$root/docs/data/evidence"
docker run --rm --network "$network" \
  --env-file "$root/.env" -e STEP01_PGHOST=postgres -e POSTGRES_PORT=5432 \
  -e STEP01_GIT_COMMIT="$(git -C "$root" rev-parse HEAD)" -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$root:/w:ro" -v "$root/docs/data/evidence:/w/docs/data/evidence" -w /w \
  --entrypoint /opt/venv/bin/python auto-ontology:latest "scripts/step01/${STEP01_SCRIPT:-check.py}" "$@"
