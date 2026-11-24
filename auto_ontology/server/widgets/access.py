"""Who may do what with widgets, and the feature flag (Step 02 §7, §12, §10.5).

Identity is the signed identity and the organisation (tenancy); authority comes from the Work business roles
(``work/permissions.py``) and the FP&A data scope (``fpa/scope.py``). Nothing in a request body grants anything.

- **read** a definition: the organisation uses the module the definition needs and the reader holds every permission
  its ``permission_policy`` requires (an HR-restricted definition also needs ``fpa:hr:detail``). Hidden definitions do
  not appear in search, counts or by id (404, never 403: no existence leak).
- **edit** (create drafts and revisions): an organisation administrator, the Head of FP&A or an FP&A analyst.
- **publish / retire / roll back**: an organisation administrator (the Widget Publisher), never an agent; with
  four-eyes on (``WIDGET_PUBLISH_FOUR_EYES``, default on) not the person who wrote the revision. A platform
  administrator gets no implicit finance data access: results always run in the reader's own FP&A scope.

``WIDGET_REGISTRY`` (default on in this branch) switches the whole registry: off, every ``/api/widgets`` route answers
404 and a widget tile on a personal dashboard says the registry is off; every other dashboard is untouched.
"""

from __future__ import annotations

import hashlib
import os
from typing import Any

from fastapi import HTTPException

from auto_ontology.server import tenancy
from auto_ontology.server.work import permissions

FLAG = "WIDGET_REGISTRY"
FOUR_EYES = "WIDGET_PUBLISH_FOUR_EYES"
EDITOR_ROLES = frozenset({"head_fpa", "fpa_analyst"})
HR_PERMISSION = "fpa:hr:detail"


def _on(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() in ("1", "true", "on", "yes")


def enabled() -> bool:
    return _on(FLAG, "1")


def four_eyes() -> bool:
    return _on(FOUR_EYES, "1")


def require_enabled() -> None:
    if not enabled():
        raise HTTPException(404, "Not found.")


def perms(tenant_id: str, user_id: str) -> set[str]:
    return permissions.permissions_of(tenant_id, user_id)


def is_admin(tenant_id: str, user_id: str) -> bool:
    return bool(user_id) and tenancy.is_org_admin(user_id, tenant_id)


def can_edit(tenant_id: str, user_id: str) -> bool:
    return is_admin(tenant_id, user_id) or bool(
        permissions.roles_of(tenant_id, user_id) & EDITOR_ROLES
    )


def need_edit(tenant_id: str, user_id: str) -> None:
    if not can_edit(tenant_id, user_id):
        raise HTTPException(
            403,
            "Only an administrator, the Head of FP&A or an FP&A analyst can draft widgets.",
        )


def need_publisher(tenant_id: str, user_id: str) -> None:
    if not is_admin(tenant_id, user_id):
        raise HTTPException(
            403,
            "Only an administrator of your organisation (the widget publisher) can do this.",
        )


def modules_of(tenant_id: str) -> tuple[str, ...]:
    t = tenancy._load(tenant_id)  # noqa: SLF001 — the store's own reader
    return tuple(t.modules) if t else ()


def can_read(
    definition: dict[str, Any],
    tenant_id: str,
    user_id: str,
    have: set[str] | None = None,
    modules: tuple[str, ...] | None = None,
) -> bool:
    """May this person discover and use this definition (module on, every required permission, HR rule)?"""
    mods = modules if modules is not None else modules_of(tenant_id)
    need_mod = definition.get("requires_module")
    if need_mod and need_mod not in mods:
        return False
    have = have if have is not None else perms(tenant_id, user_id)
    pol = definition.get("permission_policy") or {}
    if any(p not in have for p in pol.get("require") or []):
        return False
    return not (pol.get("hr_restricted") and HR_PERMISSION not in have)


def _module_title(module_id: str) -> str:
    """A module's title from the module catalogue (e.g. "Module 2 — Planning & Performance"), else its id."""
    try:
        from auto_ontology.server.packs.dashboards import modules_catalog  # noqa: PLC0415

        m = next((x for x in modules_catalog().get("modules", []) if x.get("id") == module_id), None)
        return str(m["title"]) if m and m.get("title") else module_id
    except Exception:  # noqa: BLE001 — the id is still a true answer
        return module_id


def why_not_readable(
    definition: dict[str, Any],
    tenant_id: str,
    user_id: str,
    have: set[str] | None = None,
    modules: tuple[str, ...] | None = None,
) -> str | None:
    """Why this person may not read this definition (the rule of :func:`can_read`, in words), or None when they may.
    Admin → Widgets shows it on a preview it cannot draw, instead of an unexplained "No such widget"."""
    mods = modules if modules is not None else modules_of(tenant_id)
    need_mod = definition.get("requires_module")
    if need_mod and need_mod not in mods:
        return f"needs the {_module_title(need_mod)} module, which your organisation does not use"
    have = have if have is not None else perms(tenant_id, user_id)
    pol = definition.get("permission_policy") or {}
    missing = [p for p in pol.get("require") or [] if p not in have]
    if missing:
        return f"needs the permission {', '.join(missing)}, which you do not have"
    if pol.get("hr_restricted") and HR_PERMISSION not in have:
        return f"holds HR detail: needs {HR_PERMISSION}"
    return None


def entitlement_digest(
    tenant_id: str, user_id: str, scope_public: dict[str, Any] | None
) -> str:
    """What the reader is entitled to (permissions, roles, FP&A data scope), not who they are: two readers with the
    same entitlement may share a cached result, two with different ones never do (§8.5)."""
    have = sorted(
        p
        for p in perms(tenant_id, user_id)
        if p.startswith(("fpa:", "widgets:", "work:admin"))
    )
    raw = "|".join(
        [tenant_id, ",".join(have), repr(sorted((scope_public or {}).items()))]
    )
    return hashlib.sha256(raw.encode()).hexdigest()[:24]
