"""Governed AI pre-work (Frontier Finance Step 03): the prompt library's immutable revisions and lifecycle, the one
effective-prompt resolver, the tool policy, the deterministic guards and the typed agent eval adapter.

It extends what exists and replaces nothing: the logical agent catalog lives in ``agents_registry`` (one registry),
the prompt files and the Admin library in ``packs/library.py``, capability execution in the Harness Gateway, and
decisions, gates and the audit ledger in ``work/``. Agents read and propose; people and the Work runtime decide.

- :mod:`.revisions` -- immutable prompt revisions, draft → tested → in_review → approved → active → retired, four-eyes
  for decision-critical prompts, rollback by pointer, the snapshot of legacy ``org_prompt_override`` rows;
- :mod:`.resolver` -- ``resolve_bundle``: the §4.2 layers composed server side, hashed and pinned;
- :mod:`.policy` -- the conflict rule for tenant prompts and the tool policy (declared ∩ deployed ∩ origin ∩ scope);
- :mod:`.guards` and :mod:`.contracts` -- typed results and deterministic checks (cutoff, NEEDS_DATA, units, routes);
- :mod:`.evals` -- typed agent eval cases that run without a model;
- :mod:`.router` -- the Admin API (``/api/packs/admin/ai/...``).
"""
