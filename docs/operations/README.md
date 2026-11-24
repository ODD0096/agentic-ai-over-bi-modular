# Operations

Master outline §13 (caching, reliability), §15 (IaC, deployment, DR) and §16 (observability).

## Agent Harness V3.1 — operations and deployment status

**Upgrade is planned, not fully deployed.** The [technical Harness V3.1 implementation contract](../architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md) and [finance-first roadmap](../../ROADMAP.md) are the source for future deployment changes. Current documented Docker/Helm instructions below describe the **existing stack**, and must not be read as evidence durable V3 background workers, notification outbox, certified Company Brain projector or module default-deny grants are live.

**Target operational requirements:** checkpoint/restart recovery, worker idempotency, durable in-app notifications linked to original conversations, artifact-store persistence and source-verified Opus 5.5 native decks, Company Brain event/projector replay and freshness, reliable finance audit (fail closed for material writes), separate **product analytics** and **technical telemetry/MLflow/OTel databases**, retention/privacy and cross-tenant/module isolation. Implement these with migrations and real chaos/restart tests; do not assume a healthy frontend proves the worker or publication succeeded. Follow existing baseline screenshot, auth and CI rules. **Do not change production grants or drop schemas based solely on these docs.**


## Run the app from this folder

This folder (`AI Finance Cockpit/`) is the one working version of the app: a git worktree of `~/tools/auto-ontology` on
branch `feat/product-catalogue`. The compose project name is pinned to `auto-ontology` in `docker-compose.yml`, so the
stack uses the same database volumes and network from here as from the original checkout. Running `docker compose up`
in either folder replaces the same containers: run it from one place only.

```bash
docker compose up -d --build
```

The app is at http://localhost:3000, the API at :3001. The end-to-end tests run against it from `e2e/` (`npx playwright
test`); visual baselines and their approval are described in `docs/adr/ADR-0003-visual-baselines.md`.

More: [`../../DEPLOYMENT.md`](../../DEPLOYMENT.md), [`../QUICKSTART.md`](../QUICKSTART.md), the Helm chart in `helm/`.

Not yet here: OpenTofu/Terraform, an air-gapped install, a disaster-recovery drill, OpenTelemetry.
