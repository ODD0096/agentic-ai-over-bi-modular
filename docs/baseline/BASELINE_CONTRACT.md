# Financial Baseline Processing — contract (Step 05)

Status: implemented on branch `feat/pp-baseline` (13 Nov 2026), behind `FF_BASELINE_V1` (on by default).
Spec: `FRONTIER_FINANCE_STEP_05_FINANCIAL_BASELINE_PROCESSING_SPEC_REVIEWED_v1.md`; engine-reuse prompt A
(Financial Baseline Certification). Test evidence: [BASELINE_TEST_REPORT.md](BASELINE_TEST_REPORT.md); per-slice and
per-test status: [BASELINE_CLOSURE.md](BASELINE_CLOSURE.md).

A **Financial Baseline Package** is one immutable answer to *what happened up to the closed cutoff, for this scope*:
closed actuals (FY YTD and the same fiscal months a year earlier), the approved budget comparison where it exists,
the ledger-line EBITDA bridge, balance-sheet positions at the cutoff, deterministic controls DQ-B01…B23 + MET-01 +
PROV-01, evidence-first diagnostics, and the hashes of the exact rows read. It is references and reproducible
results — never a second ledger.

## 1. Code

| Path | Role |
|---|---|
| `auto_ontology/server/baseline/calc.py` | Pure `Decimal` arithmetic: fiscal periods (§3.3), engine subtotals (§5.2), comparisons with direction, EBITDA bridge, per-entity BS residuals, one-product price/volume, driver changes, MAD anomalies, metric-conflict check, canonical hashes. Tolerance = `statements.TOLERANCE` (0.01); materiality = `budget.materiality` with the organisation's settings. |
| `baseline/snapshot.py` | Reads the contract entities through the module binding (`fpa/data.py`), hashes the in-scope rows (the Step 01 checker's normalisation — parity is a test), approved budget + frozen hash, outlook readiness (`fpa/forecast.readiness`), metric registry versions, pipeline-run evidence (`data_pipeline_run`, `etl.business_hash`), provenance. |
| `baseline/controls.py` | DQ-B01…B23, MET-01 (registry definition conflict), PROV-01 (pipeline equivalence). Verdict: `BLOCKED_HARD` / `NEEDS_REVIEW` / `CANDIDATE_VALIDATED`. |
| `baseline/diagnostics.py` | Deterministic findings (control failures, material variances vs budget and prior year, volume/price, driver movements, anomalies, forecast gap) and the guarded brief (`BaselineFinding` / `DiagnosticsResult` checked by `ai_governance.guards.verify_result`). No model call. |
| `baseline/service.py` | prepare / read / recheck / submit / certify / decide / reference / usage / readiness gate / Project Space references. |
| `baseline/store.py` | Append-only tables in `platform_store` (see §4). |
| `baseline/router.py` | `/api/finance/baselines/*` (see §3). |
| `baseline/agent.py` | Six Step 05 prompts as drafts; tool policy (typed reads, no Text-to-SQL). |
| `widgets/providers/baseline.py` | BASE-01 Financial Baseline, BASE-02 Baseline Controls, BASE-03 Baseline Diagnostics. |
| `frontend/components/baseline/BaselinePanel.tsx` | Project Space card, Baseline Inspector (pop-up), Task Cockpit review card. |
| `frontend/app/api/finance/[[...path]]/route.ts` | Next relay to the API. |

## 2. Statuses and the human path

Package status (stored at preparation): `BLOCKED_HARD` (a hard control fails), `NEEDS_REVIEW` (a conditional/advisory
control fails), `CANDIDATE_VALIDATED`. Lifecycle (derived from append-only decisions, never by updating the row):

```
CANDIDATE_VALIDATED / NEEDS_REVIEW
  └─ submit (preparer: fpa:baseline:prepare)          → IN_CERTIFICATION   (Work task → a Financial Controller)
       ├─ certify (fpa:baseline:certify, Financial Controller ≠ preparer/submitter)
       │     → CERTIFIED  (accounting sign-off of the closed actuals; Work task → Head of FP&A queue)
       │        ├─ ACCEPT_FOR_TARGETS (fpa:baseline:accept, Head ≠ preparer/submitter/certifier) → ACCEPTED_FOR_TARGETS
       │        ├─ SEND_BACK → SENT_BACK
       │        └─ REJECT    → REJECTED
       └─ SEND_BACK → SENT_BACK
ACCEPTED_FOR_TARGETS → SUPERSEDED when a later package of the same project is accepted (old one stays readable)
```

* Every act needs a reason (≥ 10 chars) and an idempotency key; it re-runs all controls on the **current** source
  first (stored as a control run, also when the act is refused). A changed source → `409 STALE_BASELINE`; a failing
  hard control → `424 FINANCE_CONTROL_FAILED`. Send-back and reject stay possible on a failing or stale package.
* `override_hard_controls` → `403 HARD_CONTROL_NOT_OVERRIDABLE` for every role, Head of FP&A included.
* Certification calls the readiness gate R4-15 for real: `projects/readiness.require_certified(tenant,
  "baseline_signoff", baseline_id=…)`. Its state is now the package's: sign-off only on passing, current controls;
  `target_approval` only on an accepted, current package (Step 06 consumes this).
* YTD-only acceptance: while no outlook is released, `allowed_use_class = YTD_ONLY`; acceptance requires
  `acknowledge_ytd_only: true` and the policy flag `FF_BASELINE_ALLOW_YTD_ONLY` (default on — owner decision: FY2026
  full year stays missing/qualified). Nov–Dec 2026 are never filled.
* Neither certification nor acceptance approves a target, a budget or a forecast (`is_official_target: false`).
* Ledger events (hash-chained `work_event`, `origin_service = finance_baseline`, `payload.project`):
  `baseline_prepared`, `baseline_rechecked`, `baseline_submitted_for_certification`, `baseline_certified`,
  `baseline_certification_sent_back`, `baseline_accepted_for_targets`, `baseline_sent_back`, `baseline_rejected`,
  `task_created`, `task_completed`, and system events `finance.baseline.accepted` / `finance.baseline.superseded`
  (idempotency keys per baseline).

Why not Work's generic `decide()`: it is bound to a published template step; W01 has no baseline step and the running
W01 instance must not be mutated (BL-R28). Decisions follow the Decision Optimization precedent: Work tasks routed by
role, append-only decision rows with the exact content hash, completed work items and ledger events.

## 3. API (`/api/finance/baselines`, organisation from the signed identity; bodies forbid extra fields)

| Method | Path | Notes |
|---|---|---|
| GET | `/state` | flag state, YTD-only policy |
| GET | `/options?project_id=` | closed cutoffs, visible entities, approved budget ref, outlook, `can_prepare` — no figures |
| GET | `/readiness?project_id=&cutoff=` | dry-run of all controls (nothing stored) |
| GET | `?project_id=` | packages of a project the reader may see (others neither shown nor counted) |
| GET | `/latest` | newest accepted, else newest package the reader's scope covers (widget inspector) |
| POST | `/prepare` | `{project_id, cutoff?, entity_ids?, target_fiscal_year?, idempotency_key}`; same key+body → replay; same key+other body → `409 IDEMPOTENCY_KEY_REUSED`; same content for the project → existing package |
| GET | `/jobs/{id}` | preparation is synchronous; the job is its package |
| GET | `/{id}` · `/{id}/metrics` · `/controls` · `/diagnostics` · `/lineage` · `/usage` | read, each re-checking project visibility and full entity coverage |
| GET | `/{id}/reference` | typed `BaselineReference` (§12.1) — accepted packages only, else `409 NOT_ACCEPTED` |
| GET | `/{id}/diff/{other}` | sources, metric versions and figures that changed |
| POST | `/{id}/submit-review` · `/request-recheck` · `/certification` · `/decision` | the human acts above |
| GET | `/projects/{pid}/activity` | the project's baseline ledger events |
| POST | `/agents/prompt-drafts` | administrators: six prompt drafts |

Errors (typed `detail.code`): `ACCESS_DENIED`, `SCOPE_GRANULARITY` (BU-only scope), `NOT_FOUND`, `STALE_BASELINE`,
`IDEMPOTENCY_KEY_REUSED`, `CUT_OFF_NOT_CLOSED` (with `closed_choices`), `FINANCE_CONTROL_FAILED`,
`HARD_CONTROL_NOT_OVERRIDABLE`, `SEGREGATION_OF_DUTIES`, `NO_INDEPENDENT_DECIDER`, `YTD_ONLY_NOT_ACKNOWLEDGED`,
`NOT_CERTIFIED`, `NOT_ACCEPTED`, `NO_ACCEPTED_BASELINE`, `YTD_ONLY_REFERENCE`, `SOURCE_TEMPORARILY_UNAVAILABLE` (503),
`NOT_ENABLED` (503).

Step 06 interface (Python): `baseline.service.require_accepted(tenant, project_id)` → `BaselineReference` or 422/409;
`record_usage(tenant, actor, baseline_id, consumer_kind, consumer_ref, require_full_year=…)` pins an exact version
(refuses a YTD-only reference to a full-year consumer).

## 4. Storage (`platform_store`, `CREATE TABLE IF NOT EXISTS`, tenant-keyed, append-only by trigger)

`fpa_baseline` (package: scope, periods, value classes, source/comparison/metric versions, outlook, provenance,
results, controls of run 1, diagnostics, manifest, limitations, `source_hash`, `content_hash`, status; unique
`(tenant, project, content_hash)`), `fpa_baseline_control_run`, `fpa_baseline_decision` (one per kind per package),
`fpa_baseline_usage`, `fpa_baseline_request` (idempotency). No Alembic revision; no P&L/BS rows copied.

Content hash = canonical JSON over tenant, project, cutoff, periods, scope, currency, source hash (pl/bs/drivers/
calendar/hierarchy/accounts/company hashes of in-scope rows), approved budget id + frozen hash, outlook state, metric
definition hashes, engine and ruleset versions, results hash. No wall-clock time, no UI state.

## 5. Value classes, scope and provenance

* KPI figures: `ACTUAL_CLOSED` (FY YTD), `PRIOR_YEAR_ACTUAL`, `BUDGET_APPROVED` (only the approved/published plan with
  an intact frozen hash; drafts are listed as ignored), `DATA_MISSING` (Nov–Dec, full year, a missing line — `null`,
  never 0). Historical operating cash flow and CAPEX paid: `NOT_CERTIFIABLE`. Net debt: the registered `net_debt`
  definition at the cutoff.
* Scope: group scope → `GROUP`, entity scope → `AUTHORIZED_SUBSET` of visible entities; BU-only scope sees no
  baseline figure (`SCOPE_GRANULARITY`). Reading requires the reader to see every entity in the package. Group figures
  are `sum_of_legal_entities` (no certified eliminations; DQ-B15 claims nothing consolidated).
* Provenance: Qarnet is `SYNTHETIC_DEMO` ("Synthetic demo dataset", warehouse tier `DIRECT_WAREHOUSE_FIXTURE`). A
  recorded ETL run whose candidate hash equals today's `pl_actual` business hash passes PROV-01 — evidence that the
  simulated SAP pipeline reproduces the ledger, never a tier upgrade (`live_source_verified: false`).

## 6. Widgets and UI

* BASE-01 Financial Baseline (kpi; filter `comparison` budget|prior_year), BASE-02 Baseline Controls (table), BASE-03
  Baseline Diagnostics (table, `ai_label_policy: deterministic`) — published templates, provider kind
  `derived_server_result`, inspector `baseline_inspector`. They read the stored package (same content hash as the
  inspector and the Task Cockpit), re-check scope on every read, and show STALE when the sources changed.
* Project Space → Overview → **Financial baseline** card (W01 projects): status, Prepare financial baseline /
  Prepare again (preparers), Open baseline → Baseline Inspector pop-up (tabs Overview · Figures · EBITDA bridge ·
  Diagnostics · Controls · Evidence & lineage · Review). Artifacts & evidence lists each package as a reference.
* Work → the certification / acceptance task opens in the Task Cockpit with the baseline review card (actions only
  when the API allows them for that reader; reason required; YTD-only acknowledgement checkbox for acceptance).

## 7. Agents and prompts

Six prompts in `modules/budgeting_fpa/prompts/ff_baseline_*.md` (§11.1–11.6), drafted per organisation through
`POST /agents/prompt-drafts` (administrators). They specialise registered agents (`ff.fpa.financial_analyst`,
`ff.fpa.diagnostics`, `ff.work.decision_preparer`); no new agent service and no model call at runtime in this slice.
Tools: `baseline.readiness/metrics/controls/diagnostics/lineage`, `work.get_allowed_routes`,
`agent.output_proposal`; `data.sql_read` is excluded and `text_sql_policy.require("agent_task")` refuses.

## 8. Not built here (see closure)

P0-H legacy screen cutover (deferred, gate: parity evidence M2 + owner decision), Step 06 target package and G1
binding, live-model LLM explanations, Data-Product-level certification registry beyond the package, consolidation
with eliminations, multi-currency translation.
