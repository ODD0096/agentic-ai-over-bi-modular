#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
# Package the running app's data for a handover (docs/HANDOVER_DATA.md): every database, the model files, the
# experiment tracking and the .env, into handover-data/ (git-ignored). The receiver starts with
# ./scripts/restore-handover.sh <the folder>.
#
#   ./scripts/make-handover.sh [folder]      default folder: handover-data
#
# The folder holds secrets (passwords, keys, password hashes): share it privately, never in git.
set -euo pipefail

cd "$(dirname "$0")/.."
OUT=${1:-handover-data}
IMG=pgvector/pgvector:pg17   # the stack's own Postgres image (has tar): nothing else is pulled

step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[33mWARNING: %s\033[0m\n' "$*" >&2; }
die() { printf '\033[31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

docker info >/dev/null 2>&1 || die "Docker is not running"
[[ "$(docker inspect -f '{{.State.Running}}' postgres 2>/dev/null)" == true ]] || die "the postgres container is not running: ./scripts/start-demo.sh first"
[[ -f .env ]] || die ".env is missing"
if [[ -n "$(git status --porcelain --untracked-files=no 2>/dev/null)" ]]; then
  warn "the working tree has uncommitted changes: the receiver gets the code of $(git rev-parse --short HEAD) only"
fi

mkdir -p "$OUT"
step "Databases (every database and role; the test suites' throw-away databases left out)"
docker exec postgres sh -c 'pg_dumpall -U "$POSTGRES_USER" --clean --if-exists \
  --exclude-database="work_test_*" --exclude-database="gov_test_*" \
  --exclude-database="difftest_*" --exclude-database="p1_metrics_*"' | gzip >"$OUT/postgres.sql.gz"
gzip -t "$OUT/postgres.sql.gz"
gunzip -c "$OUT/postgres.sql.gz" | tail -n 3 | grep -q "cluster dump complete" || die "the database dump is incomplete"

step "Model files and experiment tracking"
for v in predict mlflow; do
  docker run --rm -v "auto-ontology_${v}_data:/data:ro" -v "$PWD/$OUT:/out" --entrypoint tar "$IMG" czf "/out/${v}_data.tgz" -C /data .
done

step "Settings and the commit the data belongs to"
cp .env "$OUT/env" && chmod 600 "$OUT/env"
git rev-parse HEAD >"$OUT/COMMIT"
cat >"$OUT/README.txt" <<EOF
Frontier Finance (Agentic AI over BI) - data handover of $(date '+%d %b %Y %H:%M')

  postgres.sql.gz    every database and role (pg_dumpall), test throw-away databases left out
  predict_data.tgz   the model files (/data/predict): trained and refitted models, the FP&A cockpit's driver models
  mlflow_data.tgz    experiment tracking (optional)
  env                the .env the data was made with: SECRETS (passwords, keys) - share privately, never commit
  COMMIT             the repository commit this data belongs to

Start with it (on the receiving machine, in a clone of the repository):

  git checkout \$(cat /path/to/this/folder/COMMIT)
  ./scripts/restore-handover.sh /path/to/this/folder

Details: docs/HANDOVER_DATA.md. Fictional demo organisations only; the folder still holds secrets.
EOF

step "Done"
du -sh "$OUT"
echo "  $OUT/ for commit $(git rev-parse --short HEAD). Share it privately; the receiver runs ./scripts/restore-handover.sh $OUT"
