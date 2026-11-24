# Data Integration & Management — Phase 0: reuse-vs-missing matrix

Status: 12 Nov 2026. Phase 0 of *Data Integration & Management spec v1.1* (§18): an evidence-backed matrix of what the
spec can reuse, what must be extended and what is missing, before any seeding, Dagster work or new screens.

Evidence base:

| Source | What it is |
|---|---|
| `docs/data/FRONTIER_FINANCE_DATA_INVENTORY.md`, `…_FPA_DATA_READINESS.md` | the runtime inventory (commit `c819c7ff`, branch `feat/data-ops`; read-only SQL on the live stack, 12 Nov 2026) |
| Baseline code | `handover/main` = `fd39c070` (the spec's baseline), read with `git show` |
| This branch | `feat/budgeting-fpa` (`c91dbb54`), which carries work not yet on the baseline (agent registry, below) |
| Re-checked live, read-only, for this matrix | Qarnet journal rows (1,298, unchanged); ontology coverage Qarnet/Cedarline (still 0 terms, 0 attributes); `harness_rag.ingest_event` per tenant (new, §4) |

Labels: **REUSE** (use as is) · **EXTEND** (exists, needs a stated change) · **NEW** (nothing to build on) ·
**SPEC FIX** (the spec's statement about the repository is out of date or incomplete).

---

## 1. Corrections to the spec's repository claims (§3, §16)

| Spec says | Evidence | Correction |
|---|---|---|
| Pandera is a "P1 candidate" (§16) | `pyproject.toml:70` `pandera>=0.35.0`; used in `auto_ontology/server/predict/dataset.py:24` | **SPEC FIX**: already a dependency. Reuse it for DataFrame checks; no new library decision needed. |
| SharePoint is new work (§6.2, §11) | `auto_ontology/server/ecl_dashboard/plugins.py:1-12`: SharePoint, Outlook, Gmail per person through OAuth 2.0 (PKCE, read-only scopes, encrypted tokens, admin app registration) | **SPEC FIX**: an auth layer exists. A SharePoint *document source* (sync, versions, ACL) is still new, but it starts from this plugin, not from zero. |
| Documents/RAG: "self-service document connector/sync/version lifecycle verifiëren" (§3) | `auto_ontology/harness/rag/ingest.py:1-5`: ingest → update → revoke → delete (tombstone), tenant-scoped, ACL table `harness_rag.document_acl`, identical content is a no-op, `unsupported` results; **operator CLI only, no user route** | **EXTEND**: the lifecycle the spec asks for in §11.2 largely exists; missing is a governed sync source, a user/admin route and the coverage report. |
| Metric registry `auto_ontology/server/metrics/` (§3, §9.5) | present on `fd39c070` (13 files, incl. `lineage.py`); **absent on `feat/budgeting-fpa`** | **SPEC FIX (branch)**: the registry and the agent registry (§5 below) live on different branches. Merge before Phase 2, or the Data Ops work builds against one of them only. |
| `metrics/lineage.py` "limited lineage" (§9.3) | `lineage.py:1-6`: a plain binding column is a source; "anything computed has no single source (`None`), and is never presented as one" | Confirmed. This is exactly §9.3's honesty rule — REUSE as L1/L4 seed, extend with run/snapshot (L2). |
| Connection writes need platform admin (§3) | `server/connections/router.py:85,108,130,173,199` `platform_admin_only` | Confirmed. Tenant delegation (§14) is NEW. |
| Scheduler: start-up + 24 h (§3) | `ingestion_service/data_scheduler.py:36` `INGEST_INTERVAL = timedelta(hours=24)`; `SemanticScheduler` waits for its first pass (`ingestion_service/__main__.py:11-14,65`) | Confirmed. These are the two schedules the Dagster POC must take over or leave alone (§7.2A coexistence). |
| SQL connectors (§3) | `auto_ontology/connectors/`: postgres, mysql, snowflake, databricks (+OAuth), clickhouse, duckdb, heavydb, kyuubi, sqlite, trino, vault; read-only enforcement and statement timeouts tested | Confirmed, REUSE for source access. No SAP, file or API connector. |
| Dagster, dbt, dlt, OpenLineage | not in `pyproject.toml`; no service in `docker-compose.yml` (running services: auto-ontology, frontend, ingestion-service, collab, mlflow, pgadmin, postgres) | Confirmed absent: everything in §7.2A is NEW. |

---

## 2. Matrix per spec capability

| Spec § | Capability | Exists (path · status) | Missing | Decision |
|---|---|---|---|---|
| §6.1 | Connection lifecycle (register, test, discover, retire) | `server/connections/` + `/settings/connections`; test endpoint; metadata discovery by ingestion · VERIFIED | owner, purpose, allowlist, classification, sync mode, SLA per source; tenant-delegated rights | **EXTEND** connection record; no second registry |
| §6.2 | SAP source | none; Qarnet/Cedarline ERP-style schemas, SAP-flavoured names only (inventory §7) · PARTIAL | document ledger (BKPF/BSEG/ACDOCA-like), company code / profit centre, extract metadata | **NEW** simulated source store — label it `source-simulated` (§6.4) |
| §6.4 | Source → warehouse direction | generators write warehouses directly; Azirra sources are `pg_dump` copies **of** the warehouse (`scripts/split-azirra-sources.sh:37`) | any ETL; `ingested_at`; load audit | **NEW** — and today's demo must be labelled `warehouse-seeded`, not ETL |
| §7 | Pipeline definition, runs, retries, watermark | none for business data | `pipeline_definition`, `pipeline_run`, `source_snapshot` | **NEW** (Dagster POC) |
| §7.2A | Orchestration | `DataScheduler` (24 h metadata), `SemanticScheduler` | asset graph, checks, partitions, run store | **NEW** POC; keep the two schedulers as external assets, one schedule owner per partition |
| §8.3 | Finance hard checks FIN-DQ-01…12 | generator checks `generate.py:2235-2360` (incl. `cash_explained_by_cfo_cfi_cff`, `personnel_gl_eq_hr`, `intercompany_nets_to_zero`); engine `bs_balances`, `cash_ties` (`engine/statements.py:1104`); gate controls `server/fpa/controls.py:405-430` · IMPLEMENTED | checks as `quality_rule`/`quality_result` rows on a *snapshot*; FIN-DQ-03 (double entry) cannot pass on today's one-sided P&L feed; FIN-DQ-06 needs cash-flow facts | **EXTEND**: wrap the existing checks as asset checks; no second formula |
| §8.3 | FIN-DQ-01, 02, 04, 05, 08, 11, 12 on Qarnet data | re-run in inventory §2.5: 0 duplicates, 22/22 periods, BS 110/110, commitments chain 0 orphans, one currency · VERIFIED | — | **REUSE** the SQL as first asset checks |
| §8.3 | FIN-DQ-03 GL balanced | journal is a one-sided P&L feed by design (inventory §2.5) | balanced journals | **NEW data** only if the SAP simulation needs a document ledger; otherwise mark NOT_APPLICABLE with reason |
| §8.3 | FIN-DQ-06 Cash flow; P&L ↔ equity | no cash-flow facts; 8 dividend-like gaps, no dividend table | cash-flow / dividend facts | **NEW data (small)**, readiness rec. 8, 11 |
| §8.4 | Exception lifecycle | Work items, gates, decision packages, hash-chained `work_event` (`server/work/store.py:245-320`) · VERIFIED | `data_issue` type with DETECTED…CLOSED states | **EXTEND** Work (a data-issue item type), no separate issue store |
| §8.5 | AI Data Rescue | Work preparer pattern, grounding check (`server/grounding.py`) | diagnostics capability over DQ evidence | **NEW** agent (see §5) |
| §9.1 | Business catalog | `frontend/components/dataPage`, catalog DAL · VERIFIED for Azirra/bank | **Qarnet/Cedarline: 0 terms, 0 column attributes, 0 semantic rows; no descriptions on any table** (re-checked) | **EXTEND**: run/fix semantic compilation for the two FP&A tenants first (readiness P0-1) |
| §9.3 | Lineage L1–L5 | binding→column (`metrics/lineage.py`), catalog version, SQL snapshot per read (`harness/sql_guard.py:243-277`), evidence/package hashes | L2 run/snapshot, source→warehouse | **EXTEND** (L1, L3, L4); L2 **NEW** with the pipeline runs |
| §9.5 | One semantic source | metric registry with approval + SoD (`metrics/store.py:247`) for six modules | **no `modules/budgeting_fpa/metrics.yaml`**: EBITDA, OPEX, CAPEX in engine code only | **EXTEND**: add FP&A metrics (readiness P0-2) — prerequisite for any certified Finance product |
| §10 | Data products | contract `modules/budgeting_fpa/data/contract.yaml` (19 entities) + bindings → `server/fpa/data.py` · VERIFIED (rows read by the app) | product/version/snapshot/certification records; consumer register | **NEW** product registry over the existing contract; contract stays leading |
| §10.1 | `budget_baseline`, `forecast_baseline` | FY2026 approved (708 lines, frozen hash); working forecast 2026-11…2027-10; **no released outlook**; Qarnet FY2027 **0 budget lines** | Nov–Dec 2027 forecast; a released outlook | **EXTEND data** (readiness P0-3, P0-4) — not Data Ops work, but a blocker for the pilot |
| §11 | Knowledge ingestion | `harness/rag` lifecycle + ACL; corpus fixtures for energy and bank | **0 documents for Qarnet and Cedarline** (re-checked, §4); no sync source, no admin route | **EXTEND** + **NEW data**: Qarnet budget guidelines / target memo corpus for the pilot (§11.3) |
| §12 | Agents | agent registry, runs in `ai_agent_run`, Admin → Agents (§5) | the eight §12 capabilities | **EXTEND registry**, every new capability registered |
| §13 | Admin Data Operations | Admin "Data" group: Metrics, Connections, Zones, Tags, Rules, Sensitive data, Semantic input, Semantic compilation (`AdminShell.tsx:110-125` on `fd39c070`) | Overview, Pipelines & Runs, Data Quality, Lineage & Impact, Data Products, Knowledge Sources | **EXTEND** the existing group; keep the eight routes (§13.1) |
| §14 | RBAC | `server/scope.py` (`platform_admin_only`, `tenant_scope`), Work roles + SoD, FP&A scopes (`fpa_scope`), read-only DB roles `ro_qarnet_energy_group`, `ro_cedarline_group` | data roles (Data Engineer, Steward, Product Owner) and their grants | **EXTEND** Work roles/grants; no parallel auth system |
| §15.4 | Migrations | Alembic for `auto_ontology`; **`platform_store` tables are created at start-up (`CREATE TABLE IF NOT EXISTS` in `fpa/store.py`, `work/store.py`, `agents_registry.py`)** | — | **SPEC FIX / decision**: §15.4 forbids auto-create on requests; today's stores create on start-up. Decide whether Data Ops follows Alembic or the store pattern before Phase 2. |

---

## 3. What the pilot (Qarnet · Annual Budget FY2027 · Set Financial Targets) needs before Phase 2

In order; items 1–4 need no new data.

1. **Merge the branches**: metric registry (`fd39c070`) and agent registry (`feat/budgeting-fpa`) on one line.
2. **Ontology for Qarnet/Cedarline**: run and fix semantic compilation (44 failed runs 9–12 Nov; inventory §6.3).
3. **`modules/budgeting_fpa/metrics.yaml`**: revenue, EBITDA, OPEX, CAPEX (ΔPPE + depreciation, stated as a
   derivation), operating cash flow, net debt — one definition for products, checks, dashboards and chat.
4. **Release a Qarnet outlook** through W02 G4 (existing process).
5. **Phase 1 data, only what is verified missing**: (a) a simulated SAP source store upstream of the warehouse, so
   the first ETL is real (§6.4); (b) Nov–Dec 2027 forecast drivers; (c) dividend facts (~8 rows); (d) a Qarnet
   document set (budget guideline, target memo, KPI owner register) with ACLs; (e) FY2023–24 history only if the
   three-year trend is in scope (largest item, P2).

Not needed: re-seeding the existing Qarnet/Cedarline warehouses (clean: no nulls, no duplicates, complete periods,
balanced BS), the FP&A store, the peer data or the Work data.

---

## 4. New runtime evidence (not in the inventory)

`harness_rag.ingest_event` per tenant (read-only, 12 Nov 2026):

| Tenant | Documents ingested | Updated | Unsupported | Date |
|---|---|---|---|---|
| `demo_mena_energy_001` (Azirra) | 21 | 3 | 1 document (3 events) | 2026-11-09 |
| `sahra_gulf_bank` | 16 | 2 | 1 document (3 events) | 2026-11-09 |
| `qarnet_energy_group` | **0** | — | — | — |
| `cedarline_group` | **0** | — | — | — |

The "energy" corpus (`harness/rag/fixtures/energy_*`, e.g. `energy_c4_budget_2027_draft_restricted.md`) is Azirra's,
not Qarnet's: the spec's §11.3 example has no documents to work on.

---

## 5. The §12 agents and the agent registry

Every LLM function is a registered agent (owner decision 12 Nov 2026, `docs/AGENTS.md`, `agents_registry.py` on
`feat/budgeting-fpa`). The spec's eight capabilities map as follows; none exists yet.

| Spec capability | Kind | Authority | Registry note |
|---|---|---|---|
| `source_discovery` | default | propose | new platform agent; `ontology_builder` (exists) already proposes terms and keys from catalog metadata — extend rather than duplicate |
| `schema_mapping` | default | propose | new; reads contract + samples |
| `data_quality_diagnostics` | default | propose | new; runs only after a deterministic check failed (§12.2-1) |
| `reconciliation_explainer` | module (`budgeting_fpa`) | read | new module agent; `finance_review` (wired 12 Nov) explains tiles, not reconciliations |
| `lineage_assistant` | default | read | new |
| `knowledge_classifier` | default | propose | new; reuses `pii_detector`'s pattern |
| `data_product_readiness` | default | read | new; readiness from checks, never certifies |
| `sidekick_orchestrator` | default | — | exists as `chat_assistant` / `sql_analyst`; extend its tools, not a ninth agent |

Each run lands in `ai_agent_run` with its subject (`data_issue`, `pipeline_run`, `data_product_version`) so it shows
in the audit trails and Admin → Agents.

---

## 6. Open decisions for the owner (before Phase 1)

1. Branch line: where does Data Ops work start — `handover/main` + `feat/budgeting-fpa` merged, or one of them?
2. SAP simulation depth: a document-level ledger (enables FIN-DQ-03) or the current monthly P&L feed relabelled.
3. Migrations for the new Data Ops tables: Alembic or the platform-store start-up pattern (§15.4).
4. Three-year history (FY2023–24) in or out of the pilot.
5. Dagster POC go/no-go after the §16 acceptance run; until then the existing schedulers stay the only schedule owner.
