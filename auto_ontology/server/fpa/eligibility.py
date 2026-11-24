"""Exact per-step eligibility for Budgeting & FP&A process steps (Step 04, S04-R4-01 / R4-09).

Who may own a step of an FP&A workspace process is decided here, the same way at four moments: when the wizard plans
(``workspaces.plan``, the canonical ``projects`` facade), when the project is created, when the runtime activates the
step (``work/scope_guard.py`` → :func:`runtime_guard`) and when evidence is read or prepared on someone's behalf.

The rule is **exact coverage, never partial overlap**:

* a step's data scope is derived from the project's entity scope (``step_scope``). Every W01–W07 step today is
  entity-wide (the workspace's entities); a business-unit step would carry its own units (a later, explicit process
  extension — the current W01 collect step is analyst-owned, see docs/projects/PROJECT_CREATION_CONTRACT.md);
* an entity-wide step needs, for **every** entity in it, a grant on that entity (or ``all``). A business-unit or
  cost-centre grant never covers an entity-wide step, even when the unit sits inside one of the entities;
* a business-unit step needs each unit granted directly, or its entity, or ``all``.

The person must also still be a member of the organisation, still hold the step's Work role, and not be excluded by
segregation of duties. Nothing here grants anything: it only says yes, or why not.
"""

from __future__ import annotations

from typing import Any, Iterable

from auto_ontology.server.work import permissions

from . import data, scope as sc

POLICY = "exact_scope_v1"


def step_scope(step: dict[str, Any], entity_scope: Iterable[str]) -> dict[str, Any]:
    """The data scope a step works on. Today every FP&A template step works on the whole workspace (entity level)."""
    bus = (
        ((step.get("assignee") or {}).get("scope") or {}).get("bus")
        if isinstance(step.get("assignee"), dict)
        else None
    )
    if bus:
        return {
            "level": "bu",
            "entities": sorted(set(entity_scope)),
            "bus": sorted(set(bus)),
        }
    return {"level": "entity", "entities": sorted(set(entity_scope))}


def covers(
    s: sc.Scope, need: dict[str, Any], h: dict[str, Any]
) -> tuple[bool, str | None]:
    """Does this person's FP&A data scope cover the step's scope exactly? (``h``: ``data.hierarchy``.)"""
    if s.all:
        return True, None
    if s.empty:
        return False, "has no FP&A data scope"
    if need.get("level") == "bu":
        missing = [
            b
            for b in need.get("bus") or []
            if b not in s.bus
            and (h["bus"].get(b) or {}).get("entity_id") not in s.entities
        ]
        if missing:
            return False, f"has no data scope on business unit(s) {', '.join(missing)}"
        return True, None
    ents = need.get("entities") or []
    if not ents:
        return False, "the step names no entity"
    missing = [e for e in ents if e not in s.entities]
    if missing:
        names = [(h["entities"].get(e) or {}).get("entity_name") or e for e in missing]
        partial = (
            " (a business-unit or cost-centre grant does not cover a whole entity)"
            if (s.bus or s.cost_centers)
            else ""
        )
        return False, f"has no data scope on {', '.join(names)}{partial}"
    return True, None


def check(
    tenant_id: str,
    user_id: str,
    role: str | None,
    need: dict[str, Any],
    h: dict[str, Any],
    excluded: Iterable[str] = (),
) -> list[str]:
    """Why this person may NOT own the step now (an empty list: they may)."""
    why: list[str] = []
    if not permissions.is_member(tenant_id, user_id):
        return ["is not a member of the organisation"]
    if role and role not in permissions.roles_of(tenant_id, user_id):
        why.append(
            f"does not hold the role {permissions.ROLES.get(role, {}).get('label', role)}"
        )
    ok, reason = covers(sc.of(tenant_id, user_id), need, h)
    if not ok and reason:
        why.append(reason)
    if user_id in set(excluded):
        why.append("is excluded by segregation of duties")
    return why


def eligible(
    tenant_id: str,
    role: str,
    need: dict[str, Any],
    h: dict[str, Any],
    excluded: Iterable[str] = (),
) -> list[str]:
    """The members holding ``role`` whose scope covers the step exactly, minus segregation-of-duties exclusions."""
    ex = set(excluded)
    return [
        u
        for u in permissions.people_with_role(tenant_id, role)
        if u not in ex and covers(sc.of(tenant_id, u), need, h)[0]
    ]


# ----------------------------------------------------------------------------------------------- the runtime's guard


def runtime_guard(
    tenant_id: str, proc: dict[str, Any], step: dict[str, Any], user_id: str
) -> str | None:
    """Called by the Work runtime when it activates a step of an FP&A process, and before evidence is gathered on
    someone's behalf: ``None`` when the person may (still) work on it, else the reason. Role and SoD are checked by
    the runtime itself; this adds the FP&A data scope, recomputed now (never the wizard's stale answer)."""
    setup = proc.get("setup") or {}
    ents = setup.get("entity_scope") or []
    if not ents:
        return None  # not a scoped workspace process: nothing FP&A-specific to check
    try:
        h = data.hierarchy(tenant_id)
    except data.NeedsSetup:
        return "the organisation's FP&A hierarchy cannot be read, so the data scope cannot be verified"
    ok, reason = covers(sc.of(tenant_id, user_id), step_scope(step, ents), h)
    return None if ok else reason


def viewer_guard(tenant_id: str, proc: dict[str, Any], user_id: str) -> str | None:
    """Evidence read: may this viewer read the evidence of an FP&A process? The module's super-approver and the
    auditor read across the organisation; everyone else needs scope on the whole workspace."""
    perms = permissions.permissions_of(tenant_id, user_id)
    if {"fpa:gate:approve:any", "audit:read_all"} & perms:
        return None
    ents = (proc.get("setup") or {}).get("entity_scope") or []
    if not ents:
        return None
    try:
        h = data.hierarchy(tenant_id)
    except data.NeedsSetup:
        return "the FP&A hierarchy cannot be read"
    ok, reason = covers(
        sc.of(tenant_id, user_id), {"level": "entity", "entities": ents}, h
    )
    return None if ok else reason
