#!/usr/bin/env bash
# The frontend in dev mode on the host (hot reload), against the Docker stack: the API on :3001 and Postgres through
# the forwarder on 127.0.0.1:55432 (a local Postgres occupies :5432 on this Mac). Changes show in seconds instead of a
# 5–10 minute production build. Usage: scripts/dev-frontend.sh [port]   (default 3005)
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
set -a; . "$root/.env"; set +a
port="${1:-3005}"
export POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=55432 PYTHON_API_URL="${API_URL:-http://localhost:3011}" APP_URL="http://localhost:$port"
cd "$root/frontend"
exec node_modules/.bin/next dev -p "$port"
