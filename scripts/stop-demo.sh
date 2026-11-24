#!/usr/bin/env bash
# Stop the demo containers. Data (databases, predictions, accounts) is kept in Docker volumes;
# ./scripts/start-demo.sh starts it again where you left off.
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose stop
echo "Stopped. Start again: ./scripts/start-demo.sh   Wipe everything: ./scripts/reset-demo.sh"
