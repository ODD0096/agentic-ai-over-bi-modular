# Frontier Finance — Data Integration, Data Foundation & Legacy FP&A Deprecation

**One specification, merged 12 Nov 2026** from two owner documents:

| Source | Role in this document |
|---|---|
| *Data Integration & Management — spec v1.1* (12 Nov 2026) | the **programme**: target architecture, capabilities, Admin Data Operations, RBAC, Dagster, tests DI-01…25, Phases 0–4 |
| *Step 01 — Data Foundation, Readiness & Legacy FP&A Deprecation Prerequisites v1.0* (12 Nov 2026) | the **first executable slice** of that programme, plus a new track the programme did not have: the staged deprecation of the legacy Budgeting & FP&A experience |

Where the two disagree, §2 records the resolution. Nothing here claims runtime behaviour: every status in the Step 01
results is backed by a query, a test or a file reference ([evidence](#7-evidence-and-results-of-step-01)).

Primary tenant: Qarnet Energy Group (`qarnet_energy_group`), Annual Budget FY2027, W01 / G1 *Set scope & targets*.
Regression tenant: Cedarline Group (`cedarline_group`). Azirra Basin Energy and Sahra Gulf Bank are inventoried and
must stay unaffected.

---

## 1. Decisions that hold for the whole programme

1. **Finance-native control plane, not a new data platform.** Reuse extraction, transformation, quality and lineage
   libraries; Frontier owns finance meaning, authorisation, approvals and data-product certification (v1.1 §0).
2. **Three ingestion paths stay separate**: business-data ETL (facts move source → raw → standardised → curated),
   metadata ingestion (catalog, embeddings, semantic layer — copies no facts), document ingestion (versions, ACL,
   passages — never a booked fact or an approved assumption) (v1.1 §0, Step 01 §5.1).
3. **Dagster OSS is the preferred orchestrator, subject to a POC** (v1.1 §2.4, §16). One schedule owner per asset;
   legacy and Dagster never both publish the same partition (v1.1 §15.4, Step 01 §5.3).
4. **Deterministic first.** A PASS comes only from the existing finance engines and SQL checks
   (`modules/budgeting_fpa/engine/`, `auto_ontology/server/fpa/controls.py`, generator checks); agents read, explain
   and propose, never certify, approve or publish (v1.1 §12, Step 01 §9).
5. **One contract, one metric registry.** `modules/budgeting_fpa/data/contract.yaml` (19 entities) and the
   tenant bindings stay the only mapping; `auto_ontology/server/metrics/` with `modules/budgeting_fpa/metrics.yaml`
   is the only definition of a KPI (v1.1 §6.3, §9.5; Step 01 §2.1).
6. **Provenance tiers are shown, never upgraded silently**: `warehouse-seeded` → `source-simulated` →
   `etl-verified` (v1.1 §6.4, Step 01 §5.5).
7. **Period classes are never interchangeable**: actual (closed), YTD, prior comparable, full-year outlook, forecast,
   scenario, proposed target, approved target (Step 01 §4.1, §4.4).
8. **The legacy Budgeting & FP&A *experience* is deprecated** (dashboard IA, Planning tabs, FP&A-only screens). Its
   engines, contract, W01–W07 processes, `fpa_*` store, authorisations and audit history are kept and rehomed behind
   compatibility adapters. Nothing is deleted before the cutover gates L-01…L-12 pass (Step 01 §0, §11).
9. **Tenant isolation is default deny** in every new store, API, event, asset, cache key and agent call (v1.1 §15.4,
   Step 01 §0).
10. **No seeding before the inventory is reviewed**; Phase 1 fills only verified gaps (v1.1 §18, Step 01 §1.2).

---

## 2. Resolutions where the two documents differ

| Topic | v1.1 | Step 01 | Resolution |
|---|---|---|---|
| Scope of the first step | Phase 0 = inventory + reuse matrix | inventory + readiness + product contract + ETL check + deprecation map | Phase 0 (done: `PHASE0_REUSE_MATRIX.md`) is part of Step 01; Step 01 adds §4–§6 below |
| Inventory status words | REUSE / EXTEND / NEW (matrix) | CODE_ONLY, LOADED, TRANSFORMED, QUALITY_PASSED, CERTIFIED, MISSING, NOT_VERIFIED, BLOCKED | Step 01 words are used for **assets**; the matrix words stay for **capabilities** |
| Data-product lifecycle | DRAFT, BUILDING, BLOCKED, VALIDATED, CERTIFIED, STALE, DEPRECATED, RETIRED | `certification_state`: candidate / certified / rejected / retired | v1.1 lifecycle is canonical; Step 01 `candidate` = v1.1 `VALIDATED` (all hard checks PASS) or `BLOCKED`; `certified` needs named approvals (§5.3) |
| Rule outcomes | PASS, WARN, QUARANTINED, FAILED, NOT_RUN, NOT_APPLICABLE, OVERRIDDEN_WITH_REASON | readiness READY, READY_WITH_DISCLOSED_LIMITATIONS, BLOCKED, NOT_VERIFIED | rule outcomes per check (v1.1); readiness per period class rolls them up: any hard FAILED/NOT_RUN → BLOCKED/NOT_VERIFIED; `UNKNOWN` is never PASS |
| Check IDs | FIN-DQ-01…12 | DQ-01…18 | one list (§5.2) with both IDs |
| Test IDs | DI-01…25 | DF-AC01…21 | both kept; crosswalk in §6 |
| Pandera | P1 candidate | — | already a dependency (`pyproject.toml`), reuse |
| Metric registry | on `fd39c070`, not on the FP&A branch | assumes it exists | merged (`5fbe5689`); FP&A metrics registered (`aad77617`) |
| Admin surfaces | Admin → Data Operations (§13) | no UI in Step 01 | UI is Phase 3 / Step 08; Step 01 delivers data contracts only |
| Legacy FP&A | not covered | deprecate experience, keep engines | added as programme track D (§3) |
| Migrations | no auto-`CREATE TABLE` on requests | inspect store before adding tables | Step 01 adds **no table**; the decision Alembic vs platform-store pattern stays open (§8) |

---

## 3. Programme tracks and sequence

| Step | v1.1 phase | Content | Status |
|---|---|---|---|
| **01 Data foundation** | Phase 0 (+ prerequisites of 1–2) | inventory, readiness, product contract, ETL check, deprecation map | **this delivery** |
| 02 Widget Registry & layout contract | 3 | reuse old tiles and the forecast widget; replace the dashboard IA | not started |
| 03 Agent registry, prompts, tools, evals | 2 | the eight v1.1 §12 capabilities as registered agents | not started |
| 04 Project creation, roles, assignment | 2 | Work runtime, W01 | not started |
| Phase 1 seed (gated) | 1 | simulated SAP source store, Nov–Dec 2027 drivers, dividend facts, Qarnet documents — only verified gaps | waits for the owner's review of Step 01 |
| Dagster POC | 1–2 | one Qarnet pipeline, 5–7 assets, month partitions, hard/soft checks, replay (v1.1 §16) | waits for the open decisions (§8) |
| 05 Analyze Performance | 2 | baseline backend, diagnostics | not started |
| 06 Define Financial Targets | 2 | target lines, drivers, scenarios | not started |
| 07 Task Cockpit decisions | 2–3 | W01 G1 preserved | not started |
| 08 Widget-first dashboards + Admin Data Operations | 3 | v1.1 §13 screens | not started |
| 09 Semantic publication & refresh | 2–3 | `finance_data_product.certified` consumers | not started |
| 10 Audit, decommission legacy, E2E | 4 | DI-01…25, L-01…12, physical retirement | not started |

Each step: one spec, a critical review, test evidence, owner sign-off, then the next.

---

## 4. Step 01 — scope and user stories

**In scope**: read-only runtime inventory of all four organisations; contract-binding validation (19 entities);
deterministic data-quality checks on the contract entities; readiness per period class for Qarnet (FY2025 actuals,
FY2026 YTD, FY2026 outlook, FY2027 assumptions); candidate data-product manifests with a reproducible content hash;
the source→ETL decision gate; an executable dependency map of the legacy FP&A experience.

**Not in scope**: seeding, new tables, deleting or renaming anything (`budgeting_fpa` stays the module id), widgets,
UI, new agents, Dagster installation.

| ID | Persona | Story | Delivered by |
|---|---|---|---|
| DF-01 / US-D01 | Data Engineer / Org Admin | every source, schema, volume, refresh and route in one view | runtime inventory |
| DF-02 / US-D05 | Financial Controller | which figures are reconciled and closed | quality results per tenant |
| DF-03 | FP&A Analyst | FY2026 YTD baseline without Nov–Dec as actuals | period classes |
| DF-04 / US-D07 | Head of FP&A | is the Annual Budget data ready, which blockers matter | readiness package |
| DF-05 / US-D04 | Data Steward | missing mappings, failures, owner | blockers with routing |
| DF-06 | Admin | dependency on legacy FP&A without breaking users | dependency map + cutover gates |
| DF-07 / US-D16 | AI Sidekick | data availability without invented provenance | machine-readable evidence JSON |

---

## 5. Step 01 — contracts

### 5.1 Asset inventory record (Step 01 §3.1)

`tenant_id, database, schema, object, object_kind, row_count, min_period, max_period, contract_entity,
provenance_tier, catalog_ref, ontology_terms, status`. Fields the platform cannot supply today (`source_connection_id`
of an ETL run, `last_ingested` of facts, `run_ref`, `pipeline_version`, `owner`) are reported as **null with the
reason**, never filled.

### 5.2 Quality checks (one list)

Severity **hard** blocks a candidate; **soft** is disclosed. Tolerance 0.01 currency units where the engine uses it
(`engine/statements.py`); no other threshold is invented.

| ID | FIN-DQ | Check | Severity |
|---|---|---|---|
| DQ-01 | — | contract shape: every contract column present per entity | hard |
| DQ-02 | FIN-DQ-01 | unique grain / source record id | hard |
| DQ-03 | FIN-DQ-12 | referential integrity of entity, BU, cost centre, account | hard |
| DQ-04 | FIN-DQ-02 | actuals only in closed periods; cutoff = last closed period | hard |
| DQ-05 | — | sign: revenue positive, expense lines negative in the contract | hard |
| DQ-06 | FIN-DQ-04 | source→contract reconciliation (count and amount, journal vs `pl_actual`) | hard |
| DQ-07 | FIN-DQ-04 | every P&L account maps to one canonical line | hard |
| DQ-08 | FIN-DQ-05 | assets = liabilities + equity per entity and month | hard |
| DQ-09 | FIN-DQ-06 | cash roll-forward from cash-flow facts | hard for cash claims |
| DQ-10 | FIN-DQ-09 | FTE roll-forward and next-month opening | hard for workforce |
| DQ-11 | FIN-DQ-08 | commitments: PO has PR, GR/invoice reversals, duplicate invoices | soft (exceptions disclosed) |
| DQ-12 | — | FX for every closed month; external series carry `published_on`, none in the future | hard |
| DQ-13 | FIN-DQ-07 | intercompany / consolidation | hard for consolidated claims |
| DQ-14 | — | freshness against an approved SLA policy | soft |
| DQ-15 | — | HR position detail never in a general product | hard |
| DQ-16 | — | approved metric versions exist for the module | hard for KPI claims |
| DQ-17 | — | no forecast/scenario labelled as approved outlook | hard |
| DQ-18 | — | product snapshot carries source, run, code and check refs | hard for `etl-verified` |

FIN-DQ-03 (balanced journals) and FIN-DQ-10/11 are carried over unchanged from v1.1; on today's data FIN-DQ-03 is
NOT_APPLICABLE (the ledger is a one-sided monthly P&L feed by design — inventory §2.5).

### 5.3 Candidate data-product manifest

```yaml
product_id: finance.actuals            # one per v1.1 §10.1 product
tenant_id: qarnet_energy_group
contract_entities: [pl_actual]
period_range: [<min>, <max>]           # from the rows, never typed
cutoff_period: <last closed period>
provenance_tier: warehouse-seeded      # until an ETL run proves more
content_hash: sha256:<over the ordered contract rows>
quality: {DQ-xx: PASS|FAIL|NOT_RUN|NOT_APPLICABLE, ...}
lifecycle: VALIDATED | BLOCKED         # never CERTIFIED without named approvals
certification: {state: candidate, approvals: []}
generated_at, checker_version, git_commit
```

No snapshot id is invented: the content hash identifies the exact rows; registering it as a `data_product_version`
is Step 09 work.

### 5.4 Readiness per period class (Step 01 §4)

| Class | Rule |
|---|---|
| FY2025 actuals | 12 closed months of P&L and BS for every entity; DQ-02…08 PASS |
| FY2026 YTD | closed months up to the cutoff; **no actual row after the cutoff** |
| FY2025 comparable YTD | same months, scope and basis as FY2026 YTD |
| FY2026 full-year outlook | an `fpa_plan` of kind `outlook` (or a released forecast) **approved or published**, covering the open months; a draft forecast is not an outlook |
| FY2027 assumptions/targets | planning facts with plan, status and owner; draft ≠ approved |

Statuses: READY, READY_WITH_DISCLOSED_LIMITATIONS, BLOCKED, NOT_VERIFIED.

### 5.5 Legacy deprecation states and gates (Step 01 §11)

`ACTIVE_LEGACY → DEPRECATED_VISIBLE → SHADOW_REPLACEMENT → NEW_DEFAULT → LEGACY_READ_ONLY → RETIRED`; gates L-01…L-12
in [`docs/migration/FPA_LEGACY_DEPENDENCY_MAP.md`](../migration/FPA_LEGACY_DEPENDENCY_MAP.md). In Step 01 every item is
`ACTIVE_LEGACY`.

---

## 6. Acceptance crosswalk

| Step 01 | v1.1 | What proves it in Step 01 |
|---|---|---|
| DF-AC01 inventory | — | inventory JSON lists every database; unreachable ones explicit |
| DF-AC02 binding | DI-02 (part) | DQ-01 per entity, both tenants |
| DF-AC03 fiscal boundary | — | DQ-04 + FY2026 YTD class |
| DF-AC04 reconciliation | DI-09 | DQ-06, DQ-08 (DQ-09 NOT_RUN with reason) |
| DF-AC05 scenario isolation | — | DQ-17 |
| DF-AC06 provenance | DI-03 | source→ETL gate: `warehouse-seeded` |
| DF-AC07 idempotent replay | DI-04 | two checker runs give the same content hashes (test); pipeline replay waits for the POC |
| DF-AC08 invalid input | DI-08 | unit test: a failed hard check → BLOCKED, never VALIDATED |
| DF-AC10 cross-tenant | DI-02 | existing scope tests (not re-run here; Step 01 reads as the database owner, read-only) |
| DF-AC11 HR fields | — | DQ-15 + unit test on `fpa.data.read("position")` |
| DF-AC12 signs | — | DQ-05, DQ-06 |
| DF-AC13 metric governance | — | DQ-16 |
| DF-AC14 external vintage | — | DQ-12 |
| DF-AC15 plan store preserved | — | every connection `default_transaction_read_only = on` |
| DF-AC17 no premature deprecation | — | no file deleted; dependency map lists every live consumer |
| DF-AC18 scheduler | DI-07 | inventory: only `DataScheduler` / `SemanticScheduler`; no Dagster |
| DF-AC19 readiness endpoint | — | contract defined (§5.4) as JSON; the HTTP endpoint is Step 05 |
| DF-AC21 documentation | — | every claim cites a file, query or the evidence JSON |

DF-AC09, DF-AC16, DF-AC20 and the rest of DI-01…25 need the product registry, the POC or the UI; they stay open and
are listed in the readiness document.

---

## 7. Evidence and results of Step 01

| Deliverable | File |
|---|---|
| Runtime inventory (§3.1 fields, all tenants) | [`FRONTIER_FINANCE_RUNTIME_DATA_INVENTORY.md`](FRONTIER_FINANCE_RUNTIME_DATA_INVENTORY.md) |
| Data products, quality, readiness | [`FINANCE_DATA_PRODUCTS_READINESS.md`](FINANCE_DATA_PRODUCTS_READINESS.md) |
| W01 baseline & target input contract | [`QARNET_W01_BASELINE_TARGET_INPUT_CONTRACT.md`](QARNET_W01_BASELINE_TARGET_INPUT_CONTRACT.md) |
| Source → ETL gate and POC | [`QARNET_SOURCE_TO_ETL_POC_RESULTS.md`](QARNET_SOURCE_TO_ETL_POC_RESULTS.md) |
| Legacy dependency map | [`../migration/FPA_LEGACY_DEPENDENCY_MAP.md`](../migration/FPA_LEGACY_DEPENDENCY_MAP.md) |
| Machine-readable evidence | `docs/data/evidence/step01_*.json`, produced by `scripts/step01/check.py` and `scripts/step01/deps.py` |

Earlier inputs kept: [`FRONTIER_FINANCE_DATA_INVENTORY.md`](FRONTIER_FINANCE_DATA_INVENTORY.md),
[`FRONTIER_FINANCE_FPA_DATA_READINESS.md`](FRONTIER_FINANCE_FPA_DATA_READINESS.md),
[`PHASE0_REUSE_MATRIX.md`](PHASE0_REUSE_MATRIX.md).

---

## 8. Open owner decisions (both documents, deduplicated)

| # | Decision | Needed before |
|---|---|---|
| O-1 | SAP simulation depth: document-level ledger (enables FIN-DQ-03) or the monthly P&L feed relabelled | Phase 1 seed |
| O-2 | Migrations for new Data Ops tables: Alembic or the platform-store start-up pattern | any new table |
| O-3 | Dagster POC go/no-go and its deployment choices (run launcher, storage, code locations, secrets) | ETL changes |
| O-4 | FY2026 outlook: release one through W02 G4, or a qualified YTD-only baseline for FY2027 targets | target recommendations needing a full year |
| O-5 | FY2023–24 history in or out of the pilot | Phase 1 seed |
| O-6 | Demo disclosure wording for `warehouse-seeded` data | any demo |
| O-7 | Acceptance of the Step 01 findings and P0 exceptions | Step 02 |
