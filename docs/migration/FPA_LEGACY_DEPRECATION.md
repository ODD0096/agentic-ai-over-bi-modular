# Legacy Budgeting & FP&A experience — switched off (owner decision, 12 Nov 2026)

The owner decided to switch off and deprecate the existing Budgeting & FP&A *experience* and rebuild Planning &
Performance from the specs, one process at a time (first: W01 Annual Budget FY2027 for Qarnet). This file records
what is off, what is kept and how to roll back. Dependency evidence: [FPA_LEGACY_DEPENDENCY_MAP.md](FPA_LEGACY_DEPENDENCY_MAP.md).

## The switch

`auto_ontology/server/fpa/legacy.py` — `FF_LEGACY_FPA_UI` (server environment), **off by default**. The browser learns
it from the tenant (`features.legacy_fpa_ui`, `lib/tenant/types.ts` `legacyFpaOn`). State: `DEPRECATED_OFF`.

| Legacy item (dependency map id) | Off means |
|---|---|
| FP&A provider dashboards Planning, Budget Control, Actuals & Variance, Peer Benchmarking (UX-01…04, TILE-01) | not in the dashboard catalog (`packs/dashboards.py` skips the `budgeting_fpa` provider); the four routes show a "retired" notice (`packs/LegacyFpaGate.tsx`) |
| FP&A "All dashboards" (UX-05) | the shared `AllDashboards` page for every organisation |
| Home FP&A blocks (UX-06) | `work/home.py` returns no FP&A block |
| FP&A workspace wizard and panel (UX-07, UX-08) | hidden in Projects; FP&A templates are not offered by the generic flow (they are started by the canonical project wizard, Step 04) |
| Inline FP&A workbench (UX-09) | not mounted under dashboards |
| Admin → FP&A settings (UX-12) | not in the Admin menu; the route shows the retired notice |
| Agents `finance_review`, `peer_analyst` | listed as `deprecated` in Admin → Agents, never picked for a platform function |

## Kept, unchanged

Engines (`modules/budgeting_fpa/engine`), data contract and bindings, metrics (`metrics.yaml`), W01–W07 templates and
their running instances, `work_preparer` and `workflow_review` (the Work agents of those processes), the `fpa_*` plan
store, `/api/fpa` service routes, `fpa/data.py`, permissions and the hash-chained audit ledger. Module id
`budgeting_fpa` stays (14 templates, 58 work items carry it). No row was changed or deleted.

## Rollback

Set `FF_LEGACY_FPA_UI=1` on the API server and restart: every screen above returns as it was (test
`auto_ontology/server/tests/test_fpa_legacy_switch.py`).

## Screens

`docs/ui/screens/pp-w01/00-before-legacy-all-dashboards.jpg` (before), `01-legacy-off-all-dashboards.jpg`,
`02-legacy-planning-retired.jpg` (after).

## Workspaces, ProjectSpaces and project templates retired (owner decision, 13 Nov 2026)

`auto_ontology/server/fpa/retire_legacy.py` (`plan` / `retire` / `restore`), run as each organisation's administrator
with a reason, on the live demo store:

| Organisation | Templates retired | Processes cancelled | Open items canceled | Workspaces retired | ProjectSpaces retired |
|---|---|---|---|---|---|
| Qarnet | 7 (`fpa_w01…w07`) | 6 | 8 + 3 loose | 6 | 6 |
| Cedarline | 7 | 10 | 12 + 7 loose | 10 | 10 |

- Work's own `templates.retire` for the templates (event `template_retired`); `process_cancelled` and
  `work_item_canceled` events in the hash-chained ledger; `fpa_legacy_retired` summary event per run.
- The exact previous state of every row is stored in `fpa_legacy_retirement` (append-only). `restore` puts it back;
  tested live on Cedarline (`restore-ab17fa9b6a` restored 10 processes, 12 items, 10 workspaces exactly; re-retired
  by `retire-b83e86d0ea`). Runs were made in steps (templates/processes/workspaces → ProjectSpaces → loose items):
  restore them newest first.
- Retired ProjectSpaces are no longer listed (`work/home.py` `list_projects`); their processes, decisions and audit
  stay readable by direct link.
- Nothing was deleted. The new Planning & Performance W01 is started from its own new template, never from a retired one.

Run ids — Qarnet: `retire-3fdc6e7a43`, `retire-de0f4991e2`, `retire-97cc01471b`; Cedarline: `retire-3aad26fadc`,
(`restore-ab17fa9b6a`), `retire-b83e86d0ea`, `retire-fdd8256561`, `retire-0fd9c5ba95`.

## Step 04 cut-over (branch `feat/pp-projects`)

The canonical project wizard (`frontend/components/projects/ProjectWizard.tsx`, `POST /api/projects/plan` and
`/create-from-template`) replaces the FP&A workspace wizard for W01, on the rebuilt template `pp_w01_annual_budget`
(since Step 06: the 3-step `pp_targets_fy`; the six-stage copy is retired by `projects/retire_pp_w01.py`);
`/projects/{id}` renders the canonical Project Space. Both old screens (`fpa/Wizard.tsx`, `fpa/WorkspacePanel.tsx`)
and the old project page stay in the code and return with `FF_LEGACY_FPA_UI=1`; `/api/fpa/workspaces/*` stays as the
compatibility facade over the same writer (`fpa/workspaces.write`). Contract:
[../projects/PROJECT_CREATION_CONTRACT.md](../projects/PROJECT_CREATION_CONTRACT.md).

## Step 02 — widget mapping (13 Nov 2026)

Every legacy FP&A tile now has a canonical widget destination, generated from the code
([`docs/widgets/LEGACY_FP_AND_A_WIDGET_MAPPING.md`](../widgets/LEGACY_FP_AND_A_WIDGET_MAPPING.md)): FIN-01…04 and
PLAN-03 are served by an adapter over the same `fpa/tiles.py` computations (parity 120/120 on Qarnet and Cedarline,
[`WIDGET_PARITY_REPORT.md`](../widgets/WIDGET_PARITY_REPORT.md)); budget control, submission gap and peer tiles map to
reserved catalog entries (not built). The legacy presentation stays **DEPRECATED_OFF**; its routes, `/api/fpa`, the
`budgeting_fpa` module id, W01–W07 and the inline workbench are untouched (gate L-05 progresses; L-09 redirects and the
workbench replacement are later steps). Personal dashboards holding FP&A tiles are mapped in shadow mode only
(`POST /api/widgets/migrations/legacy-import`; no dashboard changes).
