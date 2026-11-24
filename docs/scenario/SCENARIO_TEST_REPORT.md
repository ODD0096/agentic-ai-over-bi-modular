# Scenario Simulation Engine — test report

Branch `feat/pp-scenario`, 13 Nov 2026. All runs against throw-away PostgreSQL databases (`work_test_<hex>`, dropped at
the end) on `127.0.0.1:55432`; the Qarnet and Cedarline warehouses are read read-only through the FP&A binding. Nothing
was written to the live stores.

## Environment

```bash
cd ~/tools/auto-ontology-scenario
set -a; . ./.env; set +a; export POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=55432
PY=~/tools/auto-ontology/.venv/bin/python
```

## 1. The simulation suite (new)

```bash
$PY -m pytest auto_ontology/server/simulation/tests -q -p no:cacheprovider
```

**50 passed, 0 failed, 0 skipped** (2 min 39 s). Files: `test_baseline.py` 8, `test_drivers.py` 5,
`test_engine_parity.py` 8, `test_lifecycle.py` 6, `test_legacy_fixes.py` 3, `test_widgets.py` 5, `test_security.py`
13 (7 parametrised body-authority cases), `test_agent.py` 2. Mapping to SIM-01 … SIM-48: [SCENARIO_CLOSURE.md](SCENARIO_CLOSURE.md).

## 2. Regression (one run, final branch state before the docs commit)

```bash
$PY -m pytest auto_ontology/server/simulation/tests auto_ontology/server/work/tests \
  auto_ontology/server/widgets/tests auto_ontology/server/projects/tests auto_ontology/server/ai_governance/tests \
  auto_ontology/server/packs/tests auto_ontology/server/metrics/tests modules/budgeting_fpa/engine/tests \
  modules/budgeting_fpa/tests auto_ontology/server/tests/test_route_coverage.py \
  auto_ontology/server/tests/test_fpa_legacy_switch.py auto_ontology/server/tests/test_fpa_forecast_readiness.py \
  -q -p no:cacheprovider
```

**553 passed, 0 failed, 12 skipped** (15 min 07 s). The skips are environment skips of the existing suites (unchanged
by this branch). Widget tests changed on purpose (and why): the template list and published set now include PLAN-02
and RISK-01; the reserved catalog has 11 entries (RISK-01 left it); the provider allowlist has the three
`simulation.*` providers; PLAN-03's empty state reads "No simulation baseline yet"; the legacy
`planning:scenario_ebitda` alias is `MAPPED_CORRECTED` (not parity-tested against the defective legacy figures);
`docs/widgets/LEGACY_FP_AND_A_WIDGET_MAPPING.md` + JSON regenerated with `python -m auto_ontology.server.widgets.migration`.

## 3. Static checks

| Check | Command | Result |
|---|---|---|
| Ruff lint | `~/tools/auto-ontology/.venv/bin/ruff check auto_ontology/server/simulation auto_ontology/server/widgets auto_ontology/server/projects/service.py auto_ontology/server/fpa/scenarios.py` | clean |
| Ruff format | `ruff format` on the new package, provider and widget tests | formatted (legacy `fpa/*.py` keep their existing unformatted style) |
| TypeScript | `cd frontend && npx tsc --noEmit -p .` | clean |
| ESLint | `npx eslint components/simulation/SimulationPanel.tsx types/simulation.ts components/widgets/*.tsx components/fpa/planning/ScenariosTab.tsx` | clean |
| Prettier | `npx prettier --check` on the same files | clean |
| Dependencies | `git diff bb3d18b4 -- pyproject.toml uv.lock frontend/package.json frontend/pnpm-lock.yaml` | empty (no new dependency) |

## 4. Not run

- Browser / Playwright captures (SIM-47): no dev server or container was started in this task; the integrator captures
  them on the review stack.
- `pnpm build`, `docs/openapi/backend.json` regeneration (already stale on the base branch; the new routes add to it).
- An LLM run of the Scenario Challenger (the agent stays draft; only its deterministic evidence pack is built).
