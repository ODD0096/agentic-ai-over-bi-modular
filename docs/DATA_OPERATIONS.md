# Admin → Data operations

`/admin/data-operations`, Admin → Data operations → Sources and pipelines (administrators only: the admin layout
and the API both check it; owner, 20 Nov 2026: "it must be in the admin page, only an admin may do this"; `GET /api/data-operations`, `auto_ontology/server/data_operations.py`). Built on
20 Nov 2026 from the Data Operations Full-screen Studio package (`docs/specs/
Frontier_Finance_Data_Operations_Fullscreen_Studio_Package.zip`), with the owner's choice "real data plus the
catalogue": the package's simulated walkthroughs, prefilled demo endpoints and hero banner are not built.

| Tab | Reads |
|---|---|
| Overview | KPI strip and cards over everything below |
| Sources | the organisation's connections (`dal.connections`, scoped by `tenant.databases()`) with the catalog's schemas, tables, columns and last pull; the document repositories (`datasources/documents.py`); the connector catalogue (`frontend/components/dataOperations/catalogue.ts`, 33 variants from the package) |
| Pipelines | `platform_store.data_pipeline_run` (append-only): latest run per pipeline, runs in 30 days, run history |
| Data quality | each pipeline's latest run's checks as recorded (feed runs per table; ETL runs per batch) |
| Lineage | per source: catalog → ontology (tables with a Term, certified Terms) → pipeline → into |

A catalogue entry the platform connects today (PostgreSQL, MySQL, Snowflake, Databricks) opens a real form: test, then
save, through `/api/connections` (platform administrators). Every other entry is an adapter still to be built: it
says so and lists what it will ask for. Nothing on the screen is simulated.

Corvane's data is generated, so its runs are reconciliations, not extractions: `dev_tools/corvane_pipeline_runs.py`
(daily refresh) compares each source system with the warehouse table by table (row count and every numeric column's
sum) and records one run per system, provenance `SYNTHETIC_GENERATED`.

## New connection, end to end, and Dagster (20 Nov 2026)

Owner, 20 Nov 2026: "a separate button on the main screen to make the connector … really go through it end to end, and
the tutorials"; "install Dagster for real". **+ New connection** (top right of the page) opens nine steps on the page
itself, never in a drawer; every step is real:

| Step | What happens (API, `auto_ontology/server/data_operations.py`) |
|---|---|
| Choose | a database a platform administrator provisioned for the organisation (`tenancy.offer_source_database`, `tenant_setup.offered_sources`) that it does not read yet and no other organisation reads (`addable`; never matched by name), or a catalogue entry (credentials form, or "adapter to be built") |
| Connect | `POST /api/data-operations/connections`: registered with the warehouse's server and login (no password in the browser), added to the organisation's sources (`tenancy.add_source_database`, column `tenant_setup.added_sources`), read by the catalog |
| Discover | `GET …/connections/{db}/tables`: tables, columns, primary keys, row counts; whether the catalog has read it |
| Pipeline | `POST …/pipelines`: a full copy of the chosen tables into a warehouse schema (`auto_ontology/data_ops/copy_pipeline.py`, table `platform_store.data_pipeline`); Dagster reloads and gets its assets and job |
| Mapping | each source column → warehouse column, type, and what is checked |
| Quality | `POST …/pipelines/{id}/run` launches the Dagster job; the checks (row count, every numeric sum, no empty key) run before the load commits; a failed check rolls the whole load back (`BLOCKED`) |
| Publish | `POST …/pipelines/{id}/publish` (after a run whose checks all passed): the catalog reads the warehouse again and the semantic layer compiles it; the new tables get Terms a person still certifies |
| Lineage | source table → pipeline → warehouse table → Term |
| Monitor | the pipeline's runs with their Dagster runs, and its asset graph in Dagster |

**Dagster** (`orchestration/dagster/`, compose services `dagster-webserver` on http://localhost:3070 and
`dagster-daemon`, storage in the Postgres database `dagster`): the code location `data_operations` builds, from the
pipeline definitions, one multi-asset per pipeline (its warehouse tables, each depending on its source table, with the
asset checks `row_count_matches` and `sums_match`) and a job per pipeline (a daily schedule when asked); and for Corvane
one reconciliation asset per source system (`auto_ontology/data_ops/reconcile.py`; its schedule is stopped, the host's
daily refresh runs it). Every run writes the same `data_pipeline_run` row; the Dagster run id is its batch. Without
Dagster nothing runs from the page (503), never another way. The daily feeds and Qarnet's ETL keep their own jobs.

**Tutorials** (Overview → Tutorials): *Connect Corvane's treasury system* is real — `dev_tools/gen_corvane_treasury.py`
creates the fictional database `corvane_treasury` (9 bank accounts, daily balances, 40 FX deals) and the tutorial walks
the nine steps on it, with a guide card instead of the stepper. *SAP S/4HANA Cloud* and *Databricks SQL Warehouse* are
the package's simulated walkthroughs (`frontend/components/dataOperations/Demo.tsx`, data in `demoProfiles.ts`):
marked simulated on every step; nothing connects, runs or publishes; the package's rules hold (a run before the checks,
a failed check blocks publishing, publishing needs the reviewer's sign-off). To follow the Treasury tutorial again,
remove the connection and run the generator again.

## Health, freshness, owner, and Dagster in the app (20 Nov 2026, after the review)

- Every pipeline has a **health** (`data_operations.health`): Degraded when its latest run failed or was blocked or a
  check failed; Warning when it is later than its cadence plus two hours; Healthy when it ran as expected and every check
  passed; Unknown when nothing says what to expect and it recorded no checks. Cadence: the daily feeds and the
  reconciliations every 24 hours, a pipeline built here every 24 hours when its schedule is daily, otherwise none. Its
  **owner** is the person who built it, or the platform for its own jobs. A pipeline removed since keeps its runs.
- **Orchestration** tab: Dagster's assets, schedules (start/stop) and runs for the organisation
  (`GET /api/data-operations/dagster`, `POST …/dagster/schedules/{name}`, `POST …/dagster/jobs/{job}/run`), drawn in
  the cockpit's look; Dagster's own UI embedded for platform administrators only (it spans every organisation; the CSP
  allows `DAGSTER_PUBLIC_URL` as a frame source). For production, put Dagster behind the app's login (path prefix +
  proxy) before embedding it for anyone else.
- Review and the gaps still open: `docs/verification/2026-11-20-data-operations-review/README.md`.

## Period-close readiness (20 Nov 2026)

Tab **Close** (`GET /api/data-operations/close?period=YYYY-MM`, `POST /api/data-operations/close/{entity}/{YYYY-MM}/
certify|revoke` with a reason; `auto_ontology/data_ops/close.py`, table `platform_store.close_certification`,
append-only). For the month being closed (default: last month), per legal entity and close feed: **loaded** (the
warehouse holds the entity's actuals), **reconciled** (source and warehouse agree on rows and every measure's sum, read
now), and **certified** by a person with a reason, only when every feed is ready. A certification keeps a fingerprint
of the figures; if they change afterwards the month shows "changed since certified". Corvane's feeds: GL actuals,
below-EBITDA lines, capex actuals, production, market prices (group); declared in `FEEDS` per organisation.
- **Finance checks** (same tab, 20 Nov 2026): per entity and month, within USD 1,000 — P&L sign convention, mapping
  complete, account totals ERP = warehouse, reported EBITDA ties to the ledger, capex ties to the AFE subledger; debits =
  credits is shown as not applicable for Corvane (P&L-only export). A failed check blocks certification and lists its
  records. Declared per organisation in `close.CHECKS`.

## Incidents (20 Nov 2026)

Tab **Incidents** (`GET /api/data-operations/incidents`, `POST …/incidents/sweep`, `POST …/incidents/{id}/assign|
acknowledge|resolve|expected`; `auto_ontology/data_ops/incidents.py`, tables `data_incident` and the append-only
`data_incident_event`). One incident per occurrence of a signal — a pipeline that fails or is blocked, from its first
failed run until a run succeeds (High), a late pipeline (Medium), failed finance checks, keyed by which checks (High),
figures changed after certification in any certified month of the last year (High) — found hourly by the daily-feed
worker and when the tab opens. People assign an owner, acknowledge, resolve with what was done or close as expected
with why; an incident whose signal has gone is noted, not closed by itself.

## Incremental loads and schema changes (22 Nov 2026)

Per table of a pipeline (`copy_pipeline._check_modes`): **full** (the whole table every run) or **incremental** — the
rows whose cursor (a date, timestamp or integer column) is at or after the last loaded value less a look-back, merged on
the table's primary key. Every run still reconciles the whole table, so a row deleted in the source blocks the run
until someone **re-syncs** the table (`POST …/pipelines/{id}/tables/{table}/resync`, with a reason): its next load is
full. The cursors (`data_pipeline_state`) move only when a run commits.

The pipeline records the source schema when it is defined. Before every run the source is compared with it: a removed
column, a changed type, a changed key or a missing table blocks the run without loading; new columns follow the
pipeline's policy — wait for approval (default) or add them to the warehouse table. **Approve the new schema**
(`POST …/pipelines/{id}/schema/approve`, with a reason) records the current one and reloads the changed tables in full.
Re-syncs and approvals are kept in `data_pipeline_event`; Monitor shows each table's load and cursor, the schema state
and these actions. Drilled against the database (first load; incremental with a new and a changed row; a deletion
blocks and a re-sync fixes it; a new column blocks until approved; a type change blocks).

## Production review (22 Nov 2026)

A critical review of every screen and its logic before showing it to clients; what was fixed:

* **Runs.** Every identifier is quoted (`copy_pipeline._q`, also in `reconcile.measure`). A full load fills
  `<table>__loading` and swaps it in at the end, so dashboards keep reading the live table during the copy. One run per
  pipeline at a time (a Postgres advisory lock; a second run is recorded as failed and changes nothing). The source is
  read in one `REPEATABLE READ` snapshot with a one-hour load timeout. A source that cannot be read is a recorded
  `FAILED` run. Floating-point sums are compared within a relative 1e-9. A stored connection's `sslmode` is passed
  (default `prefer`).
* **Targets.** A pipeline's target schema is its own: a schema the warehouse already has that no pipeline of the
  organisation loads (the ERP's, the planning model's) is refused, and two tables never land on one name.
* **Isolation.** Connectable databases are the ones a platform administrator provisioned for the organisation
  (`tenancy.offer_source_database`, `tenant_setup.offered_sources`), never matched by name and never one another
  organisation reads. Dagster jobs, runs and schedules are matched by exact job name (`data_operations.jobs_of`), and a
  run lookup checks its job. Dagster's own UI has no login and shows every organisation: every Dagster address in an
  answer is blanked unless the person is a platform administrator (`_strip`). The Dagster containers get only the
  variables the pipelines read, not the whole `.env`.
* **Overview.** Each pipeline's latest run and its 30-day counts come straight from SQL (no row limit). Runs of a
  removed pipeline, or older than a pipeline made again under its name, are not shown and open no incident.
* **Incidents.** See above. Each signal family is read on its own: one that fails is reported with the sweep and its
  open incidents are not taken for cleared. The tables' DDL runs once per process.
* **Close.** A month is certified only once it has ended. An entity without an EBITDA series in the warehouse gets
  "not applicable" with why. The mapping check says that a line whose cost centre has no entity holds every entity's
  month.
* **Audit.** Connecting a source, creating, running and publishing a pipeline, a Dagster job run, a schedule toggle, a
  re-sync, a schema approval and a certification or revocation each write a line in the organisation's admin audit
  trail (`org_admin_audit`, action `data_*`, shown in Admin → Audit trail). Publish says the catalog was asked and
  survives an unreachable catalog.
* **Tutorials.** The real treasury tutorial shows only where its database was set up for the organisation (Corvane).

Still open, by decision rather than by oversight: certification has no separate role (the platform has one
administrator role; separation of duties needs the roles model); Dagster's own UI has no login of its own (bound to
127.0.0.1, linked for platform administrators only); a pipeline copies 1:1 (no mapping or transformation); the close
feeds and checks are declared for Corvane only.
