# FF-B-01 / H0 — authorization and harness baseline inventory (handover from FF-V-00)

**Date:** 22 November 2026 · **Base:** `main` @ `3e7f3038` · **Status:** inventory only, **no implementation**.
FF-V-00 (ROADMAP M0) records what exists today so the parallel `FF-B-01 auth-and-brain-contract` track (ROADMAP §10)
and Harness H0 ([HARNESS_V3_UPGRADE_IMPLEMENTATION.md](HARNESS_V3_UPGRADE_IMPLEMENTATION.md) §8) start from evidence.
It does not build Company Brain, change a permission or add a grant.

## 1. What exists (EXISTING / PARTIAL / MISSING)

| Building block | Where | State | What it does today |
|---|---|---|---|
| Tenant administrator | `auto_ontology/server/tenancy.py:588` `is_org_admin` | EXISTING | exact admin role **and** assigned to this tenant; never another tenant's admin |
| Module access per person | `auto_ontology/server/packs/admin.py:570` `person_has_module` | PARTIAL | an **unlimited module is open to everyone of the organisation** (default-open); a limited one: named people, business functions, or the org admin; fails closed when the limit cannot be read |
| Work roles and permissions | `auto_ontology/server/work/permissions.py:105,121,133` `roles_of`, `permissions_of`, `need` | EXISTING | role → permission set per tenant; `need` raises 403 |
| FP&A data scope | `auto_ontology/server/fpa/scope.py` `Scope`, `of` (line 76) | EXISTING | all / entities / business units / cost centres; `allows`, `allowed_entities`, `filter` |
| FP&A group statements guard | `auto_ontology/server/fpa/tiles.py:317-324` | EXISTING | group forecast tiles withheld when the reader lacks `all` |
| FP&A overview planning tile | `auto_ontology/server/fpa/overview.py` `_planning` | **DEFECT** TS-P0-01 | group KPIs computed and shown to a BU-only reader (reproduced by FF-V-00) |
| Predictive roles | `auto_ontology/server/predict/governance.py:50,58` | EXISTING | forecast operator / approver / model developer / validator / admin |
| Agent tool allow-list | `auto_ontology/harness/sidekick/only_tools.py:28` `OnlyTheseTools`; `harness/gateway.py:102` `Gateway` | EXISTING | an agent may call only its named tools; the gateway routes capability calls |
| Agent registry and audit | `auto_ontology/server/agents_registry.py`, `ai_agent_run` | EXISTING | every model call is a named agent run, listed in Admin → Agents |
| CFO automatic access to all enabled modules | — | MISSING (target) | ROADMAP M7: CFO / Org Admin module exception without bypassing scope, approval or SoD |
| Default-deny module grants for ordinary users | — | MISSING (target) | today an unlimited module is open to all members |
| Certified business fact read for agents (Company Brain) | — | MISSING (target) | M7 |

## 2. Executed evidence in FF-V-00

| Case | Test | Level | Result |
|---|---|---|---|
| AUTH-01 BU-only reader, overview planning tile | `test_ff_v00_goldens.py::test_ts_p0_01_…` | adapter, stubbed reads | **FAIL → TS-P0-01 reproduced** (group 400 / 100 shown) |
| AUTH-01b BU-only reader, row rule | `test_ff_v00_goldens.py::test_auth_01b_…` | pure `Scope` | PASS |
| AUTH-03b revoked reader, empty scope | `test_ff_v00_goldens.py::test_auth_03b_…` | pure `Scope` | PASS |
| Existing DB-backed role and organisation tests | `test_fpa_platform.py::test_sec01_an_owner_sees_and_edits_only_their_scope`, `::test_sec02_module_off_for_one_organisation_only`, `::test_ui05_ov02_dashboards_follow_roles_and_settings`; `test_fpa_dashboards.py::test_a_budget_owner_sees_only_their_scope_and_no_group_statements`, `::test_an_outsider_sees_no_fpa_dashboard`, `::test_stored_analyses_are_keyed_by_the_readers_scope`; `work/tests/test_work_platform.py::test_items_are_tenant_isolated_and_hidden` | PostgreSQL | **7 PASS** (final run at `75edfaca`) |

## 3. Handover to FF-B-01 (NOT RUN in FF-V-00)

The fixture people (`dev_tools/fixtures/ff_v00/fixture.json` `people`) and the cases `AUTH-02…06` in
`goldens.json` (`authorization_fixtures_for_FF_B_01`) are the negative cases FF-B-01 should make executable:

- AUTH-02 another-module user (`u-tre`): `budgeting_fpa` objects, names and counts not discoverable — today
  `person_has_module` lets every member in when the module is not limited.
- AUTH-03 revoked user (`u-rev`): denied on every surface including cached insights.
- AUTH-04 other tenant (`u-tes`): no existence leak of Halvard plans, variances or forecasts.
- AUTH-05 CFO (`u-cfo`): module access never approves a W02 release outside the gate.
- AUTH-06 Org Admin (`u-adm`): configuration access does not open HDN statements beyond scope.

Gate for FF-B-01: each case executed against PostgreSQL on API, dashboard and agent tool paths, zero critical leaks
(ROADMAP §11.1 level 2).
