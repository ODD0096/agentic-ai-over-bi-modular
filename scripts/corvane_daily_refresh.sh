#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
# Corvane's morning run (owner, 19 Nov 2026: "do it for me every day"): the warehouse read as of today, through the
# whole pipeline, so "last load" and "overdue" stay true on the day of a demo.
#   1. dev_tools/gen_corvane_fpa.py --reset --split   the warehouse and its five source databases (loads up to today,
#                                                     open steps planned from today, read-only grants given back)
#   1b. dev_tools/gen_corvane_peers.py               the peers' statements and the industry benchmark as PDFs in the
#                                                     peer-filings repository, read back into the schema `peers`
#   2. scripts/corvane_app_setup.py                   the catalog ingests the six databases again
#   2b. dev_tools/corvane_ontology.py                 the Terms named from the data contract and by source system
#   2c. dev_tools/corvane_pipeline_runs.py            one reconciliation run per source system (Data → Data Operations)
#   3. scripts/corvane_cockpit_setup.py               Home's work (idempotent: creates only what is missing)
#   4. the AI refresh                                 every insight and the morning brief written again on today's rows
# Run from the AI Finance Cockpit worktree with the stack up. The forecast engine is not rerun: the series do not change.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
img=auto-ontology:latest
net=(--network auto-ontology_default --env-file .env -e POSTGRES_HOST=postgres -e POSTGRES_PORT=5432 -e PYTHONPATH=/app)
echo "== $(date '+%F %T') generator"
docker run --rm "${net[@]}" -v "$PWD":/app -w /app --entrypoint python "$img" dev_tools/gen_corvane_fpa.py --reset --split | tail -2
echo "== peer documents"
docker run --rm "${net[@]}" -v "$PWD":/app -w /app --entrypoint python "$img" dev_tools/gen_corvane_peers.py | tail -1
echo "== ledger part"  # the FP&A contract's ledger part from the regenerated ERP rows (FF-FF-11: a synthetic balance sheet)
docker run --rm "${net[@]}" -v "$PWD":/app -w /app --entrypoint python "$img" dev_tools/gen_corvane_ledger.py | tail -1
echo "== forecast publications"  # the generator rewrites predictive.*: check the published runs are still there (FF-PF-14)
docker exec auto-ontology python -c "
from auto_ontology.server import tenancy
from auto_ontology.server.predict import forecasts
t = next(t for t in tenancy.all_tenants() if t.tenant_id == 'corvane_energy_group')
print(forecasts.retry_publication(t), forecasts.publication(t.tenant_id)['runs'])
" | tail -1
echo "== catalog ingest"
docker exec -i -e FPA_DEMO_PASSWORD="$FPA_DEMO_PASSWORD" auto-ontology python - < scripts/corvane_app_setup.py | tail -1
echo "== ontology names"
docker exec -i -e CVN_CONTRACT="$(cat modules/budgeting_fpa/data/contract.cockpit.yaml)" \
  -e CVN_BINDING="$(cat modules/budgeting_fpa/data/bindings/corvane_energy_group.yaml)" \
  auto-ontology python - < dev_tools/corvane_ontology.py | head -1
echo "== reconciliation runs"
docker exec -i auto-ontology python - < dev_tools/corvane_pipeline_runs.py
echo "== Home work"
docker run --rm -u root "${net[@]}" -v "$PWD":/app -w /app --entrypoint python "$img" scripts/corvane_cockpit_setup.py | tail -3
echo "== AI refresh"
docker exec auto-ontology python -c "
from auto_ontology.server import tenancy
from auto_ontology.server.packs import refresh
t = next(t for t in tenancy.all_tenants() if t.tenant_id == 'corvane_energy_group')
r = refresh.regenerate(t, 'daily Corvane refresh')
# the API's own refresh worker may have seen the new rows first and be writing the content already
print('the refresh worker is already writing it again' if r.get('status') == 'already running' else r)
" | tail -c 400
echo "== $(date '+%F %T') done"
