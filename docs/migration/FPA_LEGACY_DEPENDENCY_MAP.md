# Legacy Budgeting & FP&A experience — dependency map and cutover gates (Step 01)

Status: 12 Nov 2026, generated on code `8b510b72` by `scripts/step01/deps.py` (tracked files, `git grep`).
Deliverable 3 of [DATA_FOUNDATION_SPEC.md](../data/DATA_FOUNDATION_SPEC.md) §7. Machine-readable, with every consumer
file: [`../data/evidence/step01_fpa_legacy_deps.json`](../data/evidence/step01_fpa_legacy_deps.json).

**Decision (owner, Step 01 §0):** the legacy Budgeting & FP&A *experience* is deprecated and removed after a safe
cutover; its engines, contract, W01–W07, `fpa_*` store, authorisations and audit history are kept. **In Step 01
nothing is deleted, renamed or redirected.** Every item below is in state `ACTIVE_LEGACY`.

---

## 1. Findings that change the plan

1. **The legacy dashboards already render through the shared shell.** `frontend/app/dashboards/{planning,
   budget-control,actuals-variance,peer-benchmarking}/page.tsx` import `PackDashboard`, not FP&A components; their
   content comes from provider tiles (`auto_ontology/server/fpa/tiles.py`, registered in `packs/dashboards.py`
   `PROVIDERS`) and the FP&A Workbench, loaded lazily by `packs/PackDashboard.tsx`. Replacing the dashboard IA is
   therefore mostly a tile/registry change (Step 02), not a page rewrite.
2. **Shared primitives live inside `components/fpa/`** (UX-13): Work and Admin import `Dialog` and `useFpa` from
   `fpa/ui`, types from `fpa/types`, and styles from `fpa.module.css`. These are `work/EditWidgetsDialog.tsx`,
   `work/NewItemDialog.tsx`, `work/Projects.tsx`, `admin/AdminFpa.tsx` and `packs/AllDashboards.tsx`. Deleting
   `components/fpa/` would break Work and All dashboards. **Extract these primitives first.**
3. **The Work runtime depends on the FP&A tiles and module id**: `work/gate_review.py`, `work/items.py` and
   `work/templates.py` reference `fpa.tiles`; `work/runtime.py`, `work/widgets.py` and the Home cockpit reference
   `budgeting_fpa`. The Work platform is kept, so these references need adapters, not deletion.
4. **Live rows carry the module id**: `platform_store.process_template` has **14** rows and `work_item` **58** rows
   with `module_id = 'budgeting_fpa'` (read-only count, 12 Nov 2026). All seven templates W01–W07 declare
   `module_id: budgeting_fpa`. Renaming the id without a mapping would orphan running processes and their audit
   (R-06: keep the id).
5. **Deep links to the four dashboards are in the module manifest and the server**:
   `modules/budgeting_fpa/module.yaml` (routes), `server/fpa/home.py` and `server/fpa/overview.py`, plus
   `fpa/DashboardFrame.tsx` and `fpa/WorkspacePanel.tsx`. The visual-QA scripts `scripts/fpa_visual_*.js` link them too.

## 2. Items, consumers and dispositions

Consumers are files **outside** the item that reference it (imports, URL strings, API paths, the module id).

| ID | Item | Disposition | Consumers | Where | Replacement | Removal condition |
|---|---|---|---|---|---|---|
| UX-01 | `app/dashboards/planning/` | DEPRECATE | 8 | `server/fpa/{home,overview}.py`, `fpa/{DashboardFrame,PeerBenchmarking,WorkspacePanel}.tsx`, `module.yaml`, `scripts/fpa_visual_*.js` | widget-first Planning & Decision Intelligence | parity, deep links, access (L-04, L-05, L-09) |
| UX-02 | `app/dashboards/budget-control/` | DEPRECATE | 6 | `server/fpa/overview.py`, `fpa/{DashboardFrame,WorkspacePanel}.tsx`, `module.yaml`, QA scripts | Performance & Control → Budget Control | commitments reconcile (L-06) |
| UX-03 | `app/dashboards/actuals-variance/` | DEPRECATE | 7 | `server/fpa/{home,overview}.py`, `fpa/{DashboardFrame,WorkspacePanel}.tsx`, `module.yaml`, QA scripts | Performance & Control → Diagnostics | parity, case links |
| UX-04 | `app/dashboards/peer-benchmarking/` | DEPRECATE | 6 | `server/fpa/overview.py`, `fpa/{DashboardFrame,WorkspacePanel}.tsx`, `module.yaml`, QA scripts | peer widgets / specialist view | peer review and evidence kept |
| UX-05 | `fpa/Overview.tsx` (FP&A All dashboards) | DEPRECATE | 1 | `app/dashboards/page.tsx` | shared `packs/AllDashboards.tsx` | All dashboards stays first for every organisation (CLAUDE.md hard rule) |
| UX-06 | `fpa/HomeBlocks.tsx` | DEPRECATE | 3 | `work/{HomeCockpit,PrioritizationColumn}.tsx`, `work/types.ts` | shared Home insights | cases, KPI values, scoped links kept |
| UX-07 | `fpa/Wizard.tsx` | DEPRECATE | 1 | `work/Projects.tsx` | Project Space + Task Cockpit | W01–W07 create/start (L-02) |
| UX-08 | `fpa/WorkspacePanel.tsx` | DEPRECATE | 1 | `work/Projects.tsx` | Project Space | artifacts, permissions (L-02, L-03) |
| UX-09 | `fpa/Workbench.tsx` | DEPRECATE | 1 | `packs/PackDashboard.tsx` (lazy import) | widget placements | edits keep their audit (L-10) |
| UX-10 | `fpa/planning/` (Planning tabs) | DEPRECATE | 1 | `server/fpa/router.py` | Widget Library + inspectors | every capability mapped (L-05) |
| UX-11 | `fpa/{BudgetControl,ActualsVariance,PeerBenchmarking,DashboardFrame}.tsx` | DEPRECATE | 0 outside `components/fpa/` | — (used from within `fpa/`) | Widget Library | mapped or retired on purpose (L-05) |
| UX-12 | `app/admin/fpa/` | DEPRECATE | 2 | `admin/AdminShell.tsx`, QA script | Admin → Finance settings / Widget Registry / Agents & Policies | settings and approvals unchanged |
| UX-13 | `fpa/{ui,types,format,embed}`, `fpa.module.css` | **EXTRACT first** | 5 | `work/{EditWidgetsDialog,NewItemDialog,Projects}.tsx`, `admin/AdminFpa.tsx`, `packs/AllDashboards.tsx` | neutral shared UI package | no non-FP&A file imports `components/fpa/` |
| API-01 | `/api/fpa/*` (proxy + `server/fpa/router.py`) | ADAPT (compatibility router) | 3 | `server/__main__.py`, `fpa/api.ts`, QA script | versioned finance APIs | consumer graph + backward-compat tests |
| API-02 | `fpa/api.ts` client | ADAPT | 1 | `admin/AdminFpa.tsx` (+ every `fpa/` component, relative imports) | generated client | no consumer left |
| TILE-01 | `server/fpa/tiles.py` | ADAPT | 5 | `packs/dashboards.py`, `work/{gate_review,items,templates}.py`, `test_fpa_dashboards.py` | Widget Registry (Step 02) | equal governed results |
| MOD-01 | module id `budgeting_fpa` | **KEEP as adapter** | 35 files + 72 live rows | `server/fpa` 15, `server/work` 6, `components/work` 3, tests, metrics, packs, tenancy, Admin, scripts | kept until each reference has a tested successor | L-02, L-03, L-10 |

## 3. Kept assets (not deprecated)

All present on `8b510b72`: `modules/budgeting_fpa/engine/`, `data/contract.yaml`, `data/bindings/`, `processes/`
(W01–W07), `metrics.yaml`; `auto_ontology/server/fpa/{data,store,controls}.py`; `auto_ontology/server/work/`;
`auto_ontology/server/metrics/`; `frontend/components/packs/{DashboardGrid,CustomDashboard}.tsx`;
`frontend/components/predict/ForecastWidget.tsx`.

## 4. States and cutover gates

`ACTIVE_LEGACY → DEPRECATED_VISIBLE → SHADOW_REPLACEMENT → NEW_DEFAULT → LEGACY_READ_ONLY → RETIRED`, behind feature
flags; never by calendar.

| Gate | Must be proven before physical deletion | First item it binds |
|---|---|---|
| L-01 | new data-product readers keep tenant / BU / HR scopes | API-01, TILE-01 |
| L-02 | W01–W07 templates load; historical instances open | UX-07, UX-08, MOD-01 |
| L-03 | `fpa_*` records readable, version hashes valid | UX-08, MOD-01 |
| L-04 | no navigation or Home deep link to a deleted route | UX-01…05, UX-13 |
| L-05 | every old KPI/visual mapped or retired on purpose | UX-10, UX-11 |
| L-06 | new figures reconcile to the old engine on the same input | UX-02 |
| L-07 | forecast widget, predictions and reviews keep their governance | kept assets |
| L-08 | role, HR, tenant, document-ACL and SoD tests pass | all |
| L-09 | old links resolve to the replacement with scope, period, version | UX-01…04 |
| L-10 | audit replay/export reconstructs old and new decisions | UX-09, MOD-01 |
| L-11 | rollback tested; no duplicate schedules | all |
| L-12 | owner signs the parity / retirement list | all |

**Order this implies:** UX-13 extraction → Widget Registry adapters for TILE-01 (Step 02) → compatibility router for
API-01 → replacements in shadow → deep-link redirects that preserve filters (L-09) → read-only legacy → retirement in
Step 10.

## 5. Limits of this map

`git grep` finds string and import references in tracked files. It does not see URLs built at run time from parts,
links stored in the database (Home cards, notifications, saved dashboards), or links outside the repository
(bookmarks, e-mails). Before L-04/L-09 these need a database scan of stored links and an access-log review. Markdown
and `docs/` are excluded on purpose.

## 6. Reproduce

```bash
python3 scripts/step01/deps.py     # writes docs/data/evidence/step01_fpa_legacy_deps.json, prints the table
```
