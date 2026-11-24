# Prompt policy, pinning and migration (Frontier Finance Step 03)

Spec §2.1, §4, §8.4-8.5, §11. What changed for prompts, how a run is pinned, how legacy state was migrated, and
what is still **NOT DONE**.

## 1. The one effective-prompt resolver

`auto_ontology/server/ai_governance/resolver.py::resolve_bundle(tenant_id, agent_id, module_id=, mode=, pinned=,
language=)` composes a logical agent's system prompt on the server from the catalog's `prompt_layers`:

| Layer | Content | Decision preparer | Workflow reviewer |
| --- | --- | --- | --- |
| 1 locked platform policy | `platform/ff_core_governance` (§9.1), never overridable | ✓ | ✓ |
| 2 role template | the prompt Work ran on before Step 03 (unchanged semantics) | `work/prepare` (`work/alternative` in the alternative mode) | `work/gate_review` |
| 3 domain policy | the module's addition, when it has one | `{module}/work_prepare` | `{module}/gate_final_review` |
| 4 workflow/task rules | per-run trusted context (routes, evidence ids, candidate) in the user message; hashable with `context_hash`, not part of the bundle | — | — |
| 5 organisation customisation | the organisation's **active, approved** revision of a layer-2/3 key replaces that layer | if active | if active |
| 6 locale | a language line (figures, units, route keys never change) | optional | optional |

The §9.7/§9.8 texts (`platform/ff_work_prepare`, `platform/ff_work_gate_review`) ship as **candidates**
(`candidate_prompts`): they enter a runtime bundle only by an organisation revision that is tested, reviewed,
approved (four-eyes) and activated. This keeps Work's business semantics unchanged at first (§8.4).

**Bundle hash** = sha256 over every layer's `(layer, key, revision_id, body_sha256)` and the language. A shipped file is
snapshotted once per body hash as a global revision row (`prompt_revision`, `tenant_id='*'`, `origin='shipped'`) so a
run pinned to it stays reproducible after the file changes.

## 2. Pinning path: from the Work outbox to the model call

Decision preparer (`work/prework.py`):

1. `runtime._enter` creates the work item and calls `prework.queue(cur, …)` in the same transaction.
2. `queue` resolves the bundle (`_pin`) and writes `agent_work_run.logical_agent`, `invocation_origin`
   (`work_auto_prepare`, or `explicit_owner_request` for ASSIST), `prompt_bundle_hash`, `prompt_pin` (bundle hash +
   every revision id and body hash, never a body) and the `agent_run_queued` ledger event with the bundle hash; then a
   `work_outbox` row `prepare`. If the bundle cannot be resolved at that moment the pin is deferred (recorded in the
   event).
3. `runtime.tick` → `_handle('prepare')` → `prework.run` → `_governed`: the organisation's switch
   (`org_agent_setting`; unreadable ⇒ refused), then `resolve_bundle(pinned=prompt_pin)` — exactly the pinned rows,
   hash re-verified. `BundleRevoked` ⇒ re-pin on the current bundle + `agent_run_repinned` event.
   `BundleUnavailable` ⇒ `PreparationRefused` ⇒ run `FAILED` with `PROMPT_BUNDLE_UNAVAILABLE`, readiness `failed`,
   ledger event with the code, **no model call**, item owner/state/version unchanged; the owner can ask again.
4. `check_model` (the module's provider/model must be one the provider layer runs), `tools_for(origin)` (tool
   policy), `gather(…, tools)` — each evidence reader only if allowed.
5. `ai_budget.for_tenant(...)` + `agents_registry.acting(pin=bundle.pin(origin))` → `_call` →
   `modules._platform.providers.structured` → `providers._run` → `agents_registry.record` writes `ai_agent_run`
   with `logical_agent`, `invocation_origin`, `prompt_bundle_hash`, `prompt_revisions`.
6. `_store_package` writes the run's `steps`, including `tool_policy` (allowed, denied, policy version, bundle hash).

Workflow reviewer (`work/gate_review.py`):

1. `decisions.decide` → `gate_review.request` (in the decision transaction) resolves and writes
   `gate_review_request.prompt_pin`, `prompt_bundle_hash`, `prompt_version = gate_final_review@<hash12>` and the
   `gate_review_requested` event with the bundle hash; outbox `postgate_review`.
2. `gate_review.run` → deterministic controls → `_governed`: switch, the reviewer's readers
   (`work.gate_candidate`, `work.control_results`, `work.decision_record`) through the tool policy, then the pinned
   bundle. Any failure ⇒ `ReviewUnavailable` ⇒ `gate_review` row `UNAVAILABLE`, the gate waits, the outbox retries;
   never a pass, never another prompt. A revoked revision is re-pinned (`gate_review_repinned`).
3. `AGENT(...)` inside `acting(pin=...)` → `ai_agent_run` as above; the `gate_review` row carries
   `prompt_bundle_hash` and `model_trace.prompt_revisions`.

## 3. Lifecycle and four-eyes evidence

`ai_governance/revisions.py`. Each transition is an append-only `prompt_revision_event` and an `org_admin_audit` row
with actor and reason.

| Transition | Who | Rule |
| --- | --- | --- |
| draft | an administrator | Immutable body; conflicts with the locked policy are stored as `policy_findings`; the locked key has no drafts |
| tested | test run | `evaluate`: conflict rule + the deterministic eval suite of every agent using the key; report in `agent_eval_run` pinned to `body_sha256` + `suite_digest` |
| in_review | the author | only from tested |
| approved | **not the author** of a decision-critical prompt (403) | needs a passed test of exactly this body and the current suite (AR-37); conflict rule again |
| active | **not the author** of a decision-critical prompt (403) | compare-and-swap on the alias; the previous active one goes back to approved |
| rollback | an administrator (four-eyes applies to the revision rolled back to) | the revision active before the current one was first activated, else the shipped file |
| retired / revoked | an administrator | an active one hands over first; `revoke` makes pinned runs re-pin |

Decision-critical keys (computed from the catalog): `work/prepare`, `work/alternative`, `work/gate_review`,
`platform/ff_core_governance`, and every module's `work_prepare`, `work_alternative`, `gate_final_review`. Evidence:
`test_ar11_s03a315_four_eyes_for_decision_critical_prompts` (author approves own → 403, author activates own → 403,
independent reviewer succeeds; a non-critical prompt may be approved by its author).

**Conflict rule** (`policy.check_prompt_text`): refuses tenant text telling the model to skip source/grounding
checks, approve/sign off/publish automatically, write or run SQL, read another organisation, treat scenarios as
actuals, ignore earlier/locked instructions, widen its rights, invent or estimate missing figures, or use a placeholder
outside the §4.5 trusted set. A sentence that forbids these is fine; all shipped prompts pass. It is one layer: the
runtime controls stay effective whatever a prompt says (tests WORK-002, AR-31, AR-25).

## 4. Legacy prompts and runs

- `org_prompt_override` (mutable current value) is **left unchanged**. `revisions.migrate_overrides(tenant, dry_run=)`
  (Admin → Prompts → Legacy overrides, or `python -m auto_ontology.server.ai_governance.revisions migrate
  [--tenant T] [--dry-run]`) imports each current row as a `legacy_import` **draft** pending review, idempotently, with
  a stored `prompt_migration_report`. Earlier bodies were overwritten in place and are **not reconstructed**.
- Runtime effect before/after:
  - non-critical prompts (tile analysis, dashboard suggestions…): the legacy override stays live through
    `packs.library.prompt_text` until a reviewed revision is activated (no behaviour change);
  - decision-critical prompts: a legacy override never had a runtime effect (Work read its files directly, §2.1); it
    still has none, and the one-step `PUT /packs/admin/library/prompts/{key}` is refused (409) for them.
- Runs recorded before pinning (`ai_agent_run`, `agent_work_run`, `gate_review_request` rows with no bundle hash) are
  labelled **`LEGACY_UNPINNED`** in the API (`pin_label`) and the Admin screens say "legacy run, prompt version not
  reproducible". No historical prompt, model or tool is back-filled.
- Legacy agent keys (`work_preparer`, `budgeting_fpa.workflow_review`, …) keep being recorded as before and resolve
  to their logical agent (`agents_registry.resolve_name`).

## 5. Migration and rollback of the change itself

- New tables are created at run time (`CREATE TABLE IF NOT EXISTS`, platform store pattern; no Alembic migration);
  new columns use `ALTER TABLE … ADD COLUMN IF NOT EXISTS`. Nothing is dropped.
- Rollback of a prompt: `rollback` (pointer), or retire the active revision. Rollback of the feature: revert the
  branch; the new tables and columns are additive and can stay.
- **NOT DONE:** the canary flag `FRONTIER_AGENT_REGISTRY_ENABLED` (§11.2) — the resolver is always on (its default
  output equals the shipped files plus the locked layer); a read-only production preflight of the migration report was
  not run (no live store was touched; only throw-away test databases).
