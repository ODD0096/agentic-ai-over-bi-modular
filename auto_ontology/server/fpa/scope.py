"""Who may see and do what in Budgeting & FP&A (spec v2.0 H1-H3; ADR-FPA-011).

Order of the checks, every request: signed person → organisation (tenancy) → module switched on for it → a permission
from the person's business roles (Work roles, ``work/permissions.py``) → their data scope (``fpa_scope`` rows: all,
an entity, a business unit or a cost centre; a grant on a parent covers its children). A person without a scope row
sees no FP&A figure: a missing scope is a deny, never "all". An administrator configures but holds no business grant
unless also given a business role.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from fastapi import HTTPException

from auto_ontology.server import tenancy
from auto_ontology.server.work import permissions

from . import data, store

MODULE = "budgeting_fpa"


@dataclass
class Scope:
    tenant_id: str
    user_id: str
    perms: set[str]
    roles: set[str]
    all: bool = False
    entities: set[str] = field(default_factory=set)
    bus: set[str] = field(default_factory=set)
    cost_centers: set[str] = field(default_factory=set)

    @property
    def empty(self) -> bool:
        return not (self.all or self.entities or self.bus or self.cost_centers)

    def can(self, perm: str) -> bool:
        return perm in self.perms

    def allows(self, entity_id: str | None = None, bu_id: str | None = None, cost_center_id: str | None = None,
               h: dict[str, Any] | None = None) -> bool:
        """May this person see a row at this place in the hierarchy? (``h``: data.hierarchy, for parents.)"""
        if self.all:
            return True
        if self.empty:
            return False
        if h is not None:
            if cost_center_id and not bu_id:
                bu_id = (h["cost_centers"].get(cost_center_id) or {}).get("bu_id")
            if bu_id and not entity_id:
                entity_id = (h["bus"].get(bu_id) or {}).get("entity_id")
        if entity_id and entity_id in self.entities:
            return True
        if bu_id and bu_id in self.bus:
            return True
        return bool(cost_center_id and cost_center_id in self.cost_centers)

    def allowed_entities(self, h: dict[str, Any]) -> list[str]:
        """Entities this person sees in full (group statements need the whole entity)."""
        if self.all:
            return sorted(h["entities"])
        return sorted(e for e in h["entities"] if e in self.entities)

    def filter(self, rows: Iterable[dict[str, Any]], h: dict[str, Any]) -> list[dict[str, Any]]:
        return [r for r in rows if self.allows(r.get("entity_id"), r.get("bu_id"), r.get("cost_center_id"), h)]

    def public(self) -> dict[str, Any]:
        return {"all": self.all, "entities": sorted(self.entities), "business_units": sorted(self.bus),
                "cost_centers": sorted(self.cost_centers), "roles": sorted(self.roles),
                "permissions": sorted(p for p in self.perms if p.startswith("fpa:"))}


def of(tenant_id: str, user_id: str) -> Scope:
    perms = permissions.permissions_of(tenant_id, user_id)
    s = Scope(tenant_id, user_id, perms, permissions.roles_of(tenant_id, user_id))
    for r in store.q("SELECT kind, ref FROM fpa_scope WHERE tenant_id=%s AND user_id=%s", (tenant_id, user_id)):
        if r["kind"] == "all":
            s.all = True
        elif r["kind"] == "entity":
            s.entities.add(r["ref"])
        elif r["kind"] == "bu":
            s.bus.add(r["ref"])
        elif r["kind"] == "cost_center":
            s.cost_centers.add(r["ref"])
    return s


def tenant_of(tenant_id: str) -> tenancy.Tenant:
    t = next((x for x in tenancy.all_tenants() if x.tenant_id == tenant_id), None)
    if t is None:
        raise HTTPException(403, {"code": "ACCESS_DENIED", "message": "No organisation."})
    return t


def denied(perm: str, action: str | None = None) -> str:
    """The refusal a person reads: what they cannot do and who can change it, never a permission code (that stays in
    the error's ``permission`` field for the screens and the audit)."""
    if perm == "fpa:read":
        return "You don't have access to FP&A dashboards. Ask your administrator for an FP&A role."
    return (f"Your role doesn't allow {action or 'this'}. Ask your administrator for an FP&A role that does.")


def require(tenant_id: str, user_id: str, perm: str = "fpa:read", *, need_scope: bool = True) -> Scope:
    """The caller's FP&A scope, or 403. The module must be on for the organisation (SEC-02)."""
    t = tenant_of(tenant_id)
    if not t.has_module(MODULE):
        tenancy.record_denial(user_id, tenant_id, f"module:{MODULE}", "fpa")
        raise HTTPException(403, {"code": "ACCESS_DENIED",
                                  "message": "Budgeting & FP&A is not switched on for your organisation."})
    from auto_ontology.server.packs import admin as packs_admin  # noqa: PLC0415 — packs.admin imports Work

    if not packs_admin.person_has_module(tenant_id, user_id, MODULE):  # B-04: an explicit grant, CFO or admin
        tenancy.record_denial(user_id, tenant_id, f"module:{MODULE}:person", "fpa")
        raise HTTPException(403, {"code": "ACCESS_DENIED",
                                  "message": "Your administrator has not given you access to Budgeting & FP&A."})
    s = of(tenant_id, user_id)
    if perm not in s.perms:
        raise HTTPException(403, {"code": "ACCESS_DENIED", "permission": perm, "message": denied(perm)})
    if need_scope and s.empty:
        raise HTTPException(403, {"code": "ACCESS_DENIED",
                                  "message": "You have no FP&A data scope yet: ask your administrator to assign "
                                             "the entities or business units you work on."})
    return s


GROUP_ONLY = ("This shows group figures, and your FP&A scope covers part of the organisation. Ask your administrator "
              "for a group-wide scope.")


def require_group(s: Scope) -> None:
    """Group figures (the planning engine's consolidated result, scenarios on it) need a group-wide scope (TS-P0-01):
    the group result is never computed and then labelled "your scope"."""
    if not s.all:
        raise HTTPException(403, {"code": "GROUP_SCOPE_REQUIRED", "message": GROUP_ONLY})


def require_hr(s: Scope) -> None:
    if "fpa:hr:detail" not in s.perms:
        raise HTTPException(403, {"code": "ACCESS_DENIED", "message": "Position and salary detail is for HR only."})


def grant(tenant_id: str, admin: str, user_id: str, kind: str, ref: str, on: bool, reason: str) -> None:
    """An organisation administrator grants or removes a data scope (never their own)."""
    permissions.need(tenant_id, admin, "fpa:configure", "Only an administrator of this organisation assigns FP&A scopes.")
    if user_id == admin:
        raise HTTPException(403, {"code": "ACCESS_DENIED", "message": "Nobody changes their own FP&A scope."})
    if kind not in ("all", "entity", "bu", "cost_center"):
        raise HTTPException(422, {"code": "MISSING_INPUT", "message": "kind is all, entity, bu or cost_center."})
    if not permissions.is_member(tenant_id, user_id):
        raise HTTPException(404, {"code": "NOT_FOUND", "message": "No such person in this organisation."})
    if len((reason or "").strip()) < 5:
        raise HTTPException(422, {"code": "MISSING_INPUT", "message": "Give a reason (at least 5 characters)."})
    ref = "*" if kind == "all" else ref
    if kind != "all":
        h = data.hierarchy(tenant_id)
        known = {"entity": h["entities"], "bu": h["bus"], "cost_center": h["cost_centers"]}[kind]
        if ref not in known:
            raise HTTPException(422, {"code": "MISSING_INPUT", "message": f"Unknown {kind} {ref}."})
    with store.tx() as cur:
        if on:
            cur.execute("INSERT INTO fpa_scope (tenant_id, user_id, kind, ref, granted_by) VALUES (%s,%s,%s,%s,%s) "
                        "ON CONFLICT DO NOTHING", (tenant_id, user_id, kind, ref, admin))
        else:
            cur.execute("DELETE FROM fpa_scope WHERE tenant_id=%s AND user_id=%s AND kind=%s AND ref=%s",
                        (tenant_id, user_id, kind, ref))
        store.event(cur, tenant_id, "fpa_scope_granted" if on else "fpa_scope_revoked", actor_type="human",
                    actor_id=admin, correlation_id=f"fpa-scope:{user_id}", reason=reason.strip(), origin_service="fpa",
                    payload={"user_id": user_id, "kind": kind, "ref": ref})
