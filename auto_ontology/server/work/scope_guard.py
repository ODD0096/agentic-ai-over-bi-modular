"""Module data-scope guards the Work runtime consults (Step 04, S04-R4-01 / R4-09).

Work knows roles and segregation of duties; a module may add its own data-scope rule for its processes (Budgeting &
FP&A: a person must cover the workspace's entities exactly, ``fpa/eligibility.py``). The runtime asks the guard when it
activates a human step — for the owner planned in the wizard and for everyone in a role queue — and the preparation
agent asks before it reads evidence on a person's behalf. A guard returns ``None`` (may) or the reason (may not);
it never grants anything. Modules are imported lazily so Work does not depend on them at import time.
"""

from __future__ import annotations

import importlib
import logging
from typing import Any, Callable

logger = logging.getLogger(__name__)

#: module id → "package.module:function" with the signature (tenant_id, proc, step, user_id) -> str | None
GUARDS: dict[str, str] = {
    "budgeting_fpa": "auto_ontology.server.fpa.eligibility:runtime_guard"
}
VIEWERS: dict[str, str] = {
    "budgeting_fpa": "auto_ontology.server.fpa.eligibility:viewer_guard"
}
#: the contract part a module's guard reads: an organisation without it has no such data scope (fpa/ledger.py)
NEEDS_LEDGER = {"budgeting_fpa"}


def _applies(tenant_id: str, module_id: str) -> bool:
    if module_id not in NEEDS_LEDGER:
        return True
    from auto_ontology.server.fpa import ledger  # noqa: PLC0415

    return ledger.on(tenant_id)


def _load(spec: str | None) -> Callable[..., str | None] | None:
    if not spec:
        return None
    mod, fn = spec.split(":")
    return getattr(importlib.import_module(mod), fn)


def _entitled(tenant_id: str, proc: dict[str, Any], user_id: str) -> str | None:
    """B-04: a module's process is for people granted the module (by name or business function), the CFO and the
    organisation's administrators; deny-default. A process of no module passes."""
    module = proc.get("module_id")
    if not module:
        return None
    try:
        from auto_ontology.server.packs import admin as packs_admin  # noqa: PLC0415

        ok = packs_admin.person_has_module(tenant_id, user_id, module)
    except Exception as exc:  # noqa: BLE001 — fails closed
        logger.warning("module entitlement check failed for %s/%s: %s", proc.get("id"), user_id, exc)
        return "the module access check could not run"
    return None if ok else "this person has no access to the module"


def check(
    tenant_id: str, proc: dict[str, Any], step: dict[str, Any], user_id: str
) -> str | None:
    """May ``user_id`` own (or have evidence read for) this step of this process, by the module grant (B-04) and the
    module's data scope? Fails closed: a guard that raises answers with a reason, never with a yes."""
    if no := _entitled(tenant_id, proc, user_id):
        return no
    fn = _load(GUARDS.get(proc.get("module_id") or "")) if _applies(tenant_id, proc.get("module_id") or "") else None
    if fn is None:
        return None
    try:
        return fn(tenant_id, proc, step, user_id)
    except Exception as exc:  # noqa: BLE001 — a broken check is a "no", visibly
        logger.warning("scope guard failed for %s/%s: %s", proc.get("id"), user_id, exc)
        return "the data-scope check could not run"


def viewer(tenant_id: str, proc: dict[str, Any], user_id: str) -> str | None:
    """May ``user_id`` read the evidence of this process (re-checked at every read)?"""
    if no := _entitled(tenant_id, proc, user_id):
        return no
    fn = _load(VIEWERS.get(proc.get("module_id") or "")) if _applies(tenant_id, proc.get("module_id") or "") else None
    if fn is None:
        return None
    try:
        return fn(tenant_id, proc, user_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "viewer guard failed for %s/%s: %s", proc.get("id"), user_id, exc
        )
        return "the data-scope check could not run"
