#!/usr/bin/env bash
# Remove the demo containers AND their volumes (all databases, accounts, predictions, uploaded files), then
# optionally start from scratch. .env is kept, so the same passwords and model settings are used again.
#
#   ./scripts/reset-demo.sh          asks for confirmation, wipes, then runs start-demo.sh
#   ./scripts/reset-demo.sh --yes    no question
#   ./scripts/reset-demo.sh --wipe-only
set -euo pipefail
cd "$(dirname "$0")/.."
YES=0; START=1
for a in "$@"; do
  case "$a" in
    --yes|-y) YES=1 ;;
    --wipe-only) START=0 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done
if [[ $YES == 0 ]]; then
  read -r -p "This deletes every demo database and volume of this project (docker compose down -v). Continue? [y/N] " ans
  [[ "$ans" == y || "$ans" == Y ]] || { echo "Nothing changed."; exit 0; }
fi
docker compose down -v --remove-orphans
echo "Wiped."
if [[ $START == 1 ]]; then exec ./scripts/start-demo.sh; fi
