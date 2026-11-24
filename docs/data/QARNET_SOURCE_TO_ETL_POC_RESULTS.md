# Qarnet — source → ETL decision gate and POC results (Step 01)

Status: 12 Nov 2026, on code `8b510b72`. Deliverable 5 of [DATA_FOUNDATION_SPEC.md](DATA_FOUNDATION_SPEC.md) §7.

## Result: **POC NOT_EXECUTED · provenance `warehouse-seeded` · ETL_NOT_VERIFIED**

## 1. The decision gate (Step 01 §5.5), answered with runtime evidence

| Question | Answer | Evidence (`evidence/step01_inventory.json` → `etl_gate`) |
|---|---|---|
| Are source stores seeded independently, or copied from the warehouse? | Qarnet has **no source store**: `generate.py --load` writes the warehouse `qarnet_energy_group` directly. (Azirra's five "source" databases are `pg_dump` copies of its warehouse.) | `qarnet_warehouse_written_by_generator: true`, `azirra_sources_are_copies_of_warehouse: true` |
| Is `erp_gl.journal_line` extracted by a running Dagster pipeline? | **No.** Dagster, dbt, dlt and OpenLineage are not dependencies; no orchestrator service in `docker-compose.yml`; no pipeline-run, materialisation, source-snapshot or ingest-batch table in any database | `orchestrator_dependencies` all false; `run_or_ingest_tables` = MLflow's `runs` only |
| Does a source-row change produce a new raw / silver / curated version? | No layers exist | — |
| Can the same source vintage be replayed without new financial rows? | No replay path exists. The **checker** is replay-safe: two runs gave identical content hashes for all 12 products | readiness doc §2 |
| Is the catalog/ontology binding refreshed after a publication? | No publication exists; the catalog refreshes on the metadata schedule (start-up + 24 h, `ingestion_service/data_scheduler.py`) | inventory §1 |

Schedule owners today, per asset: business tables — **none** (generator, run by hand); catalog metadata —
`DataScheduler`; semantic layer — `SemanticScheduler`. No asset has two owners (DF-AC18).

## 2. Why the POC was not executed in Step 01

1. **No source to extract from.** An honest source → warehouse run needs a source store upstream of the warehouse.
   Creating it is Phase 1 seeding, which Step 01 forbids until the owner has reviewed this inventory (spec §1 decision
   10), and it needs decision **O-1** (SAP simulation depth).
2. **Dagster is not in the stack.** Adding it is a new dependency and up to three new services; that needs
   decision **O-3** (go/no-go, run launcher, storage, code locations, secrets) and a licence/version check (v1.1 §16).
3. A POC that read the warehouse and wrote it back as "raw" would be the warehouse-as-source pattern v1.1 §6.4 forbids
   presenting as ETL.

## 3. The smallest honest POC (ready to start once O-1 and O-3 are decided)

Scope (Step 01 §5.5): **one journal feed and one operational-driver feed**, Qarnet, month partitions.

```text
source.qarnet_sap_sim.journal_line       separate database, generated independently (Phase 1), document grain if O-1 says so
  → raw.qarnet.gl_journal_batch           append-only, batch id, watermark, checksum
  → silver.qarnet.gl_standardized         sign, entity/BU/CC/account mapping, reversals kept
  → candidate.qarnet.pl_actual            contract shape (contract.yaml), same binding semantics
  → checks                                DQ-01…08 + generator SQL_CHECKS, reused from scripts/step01/check.py
  → candidate manifest                    content hash + run ref (DQ-18 can then pass)
source.qarnet_sap_sim.driver_actual → raw → silver → candidate.qarnet.driver_actual → checks
```

Acceptance (v1.1 §16 and Step 01 §13): 5–7 asset nodes; two runs on the same input give the same hashes and no new
rows; a late-data rerun creates a new version and keeps the old one; a failed hard check blocks the candidate;
source failure shows a failed run, never `success`; tenant filter in the backend; one schedule owner per partition.
**Equivalence check:** the POC's `candidate.qarnet.pl_actual` must hash equal to today's `finance.actuals`
(`sha256:2465a3a4…`) when the source holds the same facts. That proves the ETL reproduces the warehouse without
changing a figure.

## 4. Commands

Today (read-only evidence):

```bash
scripts/step01/run_in_docker.sh                 # inventory, checks, readiness, hashes
python3 scripts/step01/deps.py                  # legacy FP&A dependency manifest
uv run pytest scripts/step01/tests -q           # decision-rule unit tests
```

After O-1 / O-3, the POC adds `dagster` via `uv add` (version chosen after the compatibility check) and a
`data_orchestration` package (v1.1 §15.1). Nothing in Step 01 pre-empts those choices.

---

## Update 12 Nov 2026 (overnight build, branch `feat/pp-w01`) — **source → ETL demonstrated (without Dagster)**

The owner approved the build. The smallest honest pipeline now exists and was run on the live stack:

| Step | Implementation | Result (run 1) |
|---|---|---|
| Source | `auto_ontology/data_ops/sap_sim.py` → new database `qarnet_sap_sim`, schema `sap` (`t001`, `cepc`, `csks`, `ska1`, `bkpf`, `bseg`), built from the generator's in-memory company model (`build_qarnet`), **not copied from the warehouse**; every document balances via clearing account `199999` | 110 documents, 1,408 lines |
| Extract → raw | `auto_ontology/data_ops/etl.py` — watermark on `bkpf.cpudt`, one batch with a sha256 checksum, append-only `raw.batch/bkpf/bseg` in new database `qarnet_etl` | batch `batch-ff71e5226087` |
| Silver | latest version per source line, clearing dropped, SAP codes → contract ids via the warehouse masters (unmapped codes are reported, never defaulted), debit/credit → `amount_dc` | 1,298 lines |
| Candidate | `candidate.pl_actual` in the contract shape (profit-effect sign) | 1,298 rows |
| Checks | FIN-DQ-03 balanced documents: 0 unbalanced · unmapped codes: 0 · unique source ids · source ↔ candidate count 1,298 = 1,298 · amount 43,158,831,371.84 = 43,158,831,371.84 · **equivalence with today's warehouse `pl_actual`: identical business hash** | all PASS → status `SUCCEEDED`, tier `DERIVED_VALIDATED` |
| Replay (run 2, no source change) | watermark finds nothing new; nothing written | status `NO_CHANGE` |
| Run record | `platform_store.data_pipeline_run`, append-only (trigger refuses update/delete) | 2 rows |

Unit tests: `auto_ontology/data_ops/tests/test_etl_units.py` (6 passed). Commands (from the worktree):

```bash
~/tools/pp-stack/job.sh -m auto_ontology.data_ops.sap_sim build   # creates/refreshes qarnet_sap_sim only
~/tools/pp-stack/job.sh -m auto_ontology.data_ops.etl run         # one run (twice → NO_CHANGE)
```

What this proves: the warehouse's P&L actuals can be reproduced, row for row, from a separate SAP-shaped source by a
recorded, idempotent pipeline. What it does not change: the app still reads the warehouse fixture, so the products
stay `DIRECT_WAREHOUSE_FIXTURE` until the candidate is promoted (Step 09 publication). Dagster is still **not**
installed (decision O-3): the pipeline is plain Python with its own run record and no scheduler (one schedule
owner: none). Only `pl_actual` is covered; drivers, balances, commitments and HR are not.
