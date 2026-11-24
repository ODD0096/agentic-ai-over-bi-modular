# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""API route handlers for semantic zones."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select

from auto_ontology.dal import schema as sch
from auto_ontology.dal import zones as dal
from auto_ontology.dal.session import store
from auto_ontology.server import tenancy
from auto_ontology.server.responses import IdResponse, ZoneListResponse, ZoneResponse

router = APIRouter()


class ZoneCreate(BaseModel):
    name: str
    description: str | None = None
    color: str
    items: list[str]
    created_by: str | None = None  # ignored: the creator is the signed caller


class ZoneUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    color: str | None = None
    items: list[str] | None = None


class ZoneStatusUpdate(BaseModel):
    enabled: bool


def _caller(request: Request) -> str:
    """The signed caller (verified by the identity middleware); never a user id from the URL or body."""
    uid = request.headers.get(tenancy.USER_HEADER)
    if not uid:
        raise HTTPException(status_code=401, detail="Sign in first.")
    return uid


def _database_ids(names: list[str]) -> set[str]:
    if not names:
        return set()
    rows = store().query_read(select(sch.catalog_database.c.id).where(sch.catalog_database.c.name.in_(names)))
    return {r["id"] for r in rows}


def _scope(request: Request) -> tuple[str, set[str] | None, set[str]]:
    """(caller, visible zone ids or None for all, the caller organisation's catalog database ids).

    Zones are catalog access rules. A platform administrator sees every zone; anyone else only the zones that
    touch their own organisation's databases."""
    uid = _caller(request)
    if tenancy.is_platform_admin(uid):
        return uid, None, set()
    tenant = tenancy.require(request)
    own = _database_ids(tenant.databases())
    return uid, (set(dal._zones_touching(list(own))) if own else set()), own  # noqa: SLF001


def _outside(own: set[str]) -> list[str]:
    rows = store().query_read(select(sch.catalog_database.c.id))
    return [r["id"] for r in rows if r["id"] not in own]


def _require_manage(request: Request, zone_id: str | None = None, item_ids: list[str] | None = None) -> str:
    """Who may change zones: a platform administrator, or an organisation administrator for zones and items that
    lie entirely inside their own organisation's databases. Raises 403 otherwise."""
    uid, _, own = _scope(request)
    if tenancy.is_platform_admin(uid):
        return uid
    tenant = tenancy.require(request)
    if not tenancy.is_org_admin(uid, tenant.tenant_id) or not own:
        raise HTTPException(status_code=403, detail="Only admins can perform this action")
    if item_ids:
        if not set(dal._databases_for_items(item_ids)) <= own:  # noqa: SLF001
            raise HTTPException(status_code=403, detail="Those items belong to another organisation.")
    if zone_id is not None:
        others = _outside(own)
        if zone_id not in set(dal._zones_touching(list(own))) or (  # noqa: SLF001
            others and zone_id in set(dal._zones_touching(others))  # noqa: SLF001
        ):
            raise HTTPException(status_code=404, detail=f"Zone {zone_id!r} not found")
    return uid


@router.get("/zones", response_model=ZoneListResponse)
def list_zones(request: Request, uid: str | None = Query(None, description="Ignored; the caller is signed")) -> dict:
    """The zones the caller may see: every zone for a platform administrator, otherwise those on their own
    organisation's databases."""
    _, visible, _ = _scope(request)
    rows = [r for r in dal.list_zones() if visible is None or r.get("id") in visible]
    return {"data": rows, "count": len(rows)}


@router.get("/zones/{zone_id}", response_model=ZoneResponse)
def get_zone(
    zone_id: str,
    request: Request,
    uid: str | None = Query(None, description="Ignored; the caller is signed"),
) -> dict:
    """Return one zone with its catalog data items (only a zone the caller may see)."""
    _, visible, _ = _scope(request)
    row = dal.get_zone_by_id(zone_id) if visible is None or zone_id in visible else None
    if row is None:
        raise HTTPException(status_code=404, detail=f"Zone {zone_id!r} not found")
    return {"data": row}


@router.post("/zones", status_code=201, response_model=ZoneResponse)
def create_zone(body: ZoneCreate, request: Request) -> dict:
    """Create a zone and attach catalog items. Platform admin, or organisation admin for their own items."""
    _require_manage(request, item_ids=body.items)
    normalized_name = body.name.strip()
    if normalized_name == "":
        raise HTTPException(status_code=400, detail="Zone name is required")
    try:
        row = dal.create_zone(
            name=normalized_name,
            description=body.description,
            color=body.color,
            item_ids=body.items,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"data": row}


@router.patch("/zones/{zone_id}", response_model=ZoneResponse)
def update_zone(zone_id: str, body: ZoneUpdate, request: Request) -> dict:
    """Update zone fields and optionally replace catalog data items (same rights as creating one)."""
    _require_manage(request, zone_id=zone_id, item_ids=body.items if "items" in body.model_fields_set else None)
    field_updates: dict[str, str | None] = {}
    provided_fields = body.model_fields_set

    if "name" in provided_fields:
        raw_name = body.name or ""
        normalized_name = raw_name.strip()
        if normalized_name == "":
            raise HTTPException(status_code=400, detail="Zone name is required")
        field_updates["name"] = normalized_name

    if "description" in provided_fields:
        normalized_description = (body.description or "").strip()
        field_updates["description"] = normalized_description or None

    if "color" in provided_fields:
        field_updates["color"] = body.color

    try:
        row = dal.update_zone(
            zone_id=zone_id,
            updates=field_updates,
            item_ids=body.items if "items" in provided_fields else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if row is None:
        raise HTTPException(status_code=404, detail=f"Zone {zone_id!r} not found")
    return {"data": row}


@router.delete("/zones/{zone_id}", response_model=IdResponse)
def delete_zone(zone_id: str, request: Request) -> dict:
    """Delete one zone by id (same rights as creating one)."""
    _require_manage(request, zone_id=zone_id)
    if not dal.delete_zone(zone_id):
        raise HTTPException(status_code=404, detail=f"Zone {zone_id!r} not found")
    return {"data": {"id": zone_id}}


@router.patch("/zones/{zone_id}/status", response_model=ZoneResponse)
def set_zone_status(
    zone_id: str,
    body: ZoneStatusUpdate,
    request: Request,
    admin_uid: str | None = Query(None, description="Ignored; the caller is signed"),
) -> dict:
    """Enable or disable a zone.  Requires admin role.

    Disabling clears the zone's ``enabled`` flag
    (re-enabling reverses it), which immediately revokes the catalog access
    the zone granted without deleting it.
    """
    _require_manage(request, zone_id=zone_id)
    row = dal.set_zone_enabled(zone_id, body.enabled)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Zone {zone_id!r} not found")
    return {"data": row}
