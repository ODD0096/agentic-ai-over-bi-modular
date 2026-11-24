"""Widget placements: where an instance is shown, on which host, at which place (Step 02 §11.2).

P0 host: a person's own dashboard (``user_dashboard``, rendered by the existing ``CustomDashboard`` /
``DashboardGrid``). Adding a widget writes a placement row and a tile reference ``{source: "widget", placement_id,
instance_id}`` on that dashboard — the dashboard owns its layout, the placement records the reference, the instance
holds the configuration, the provider holds the figures. Project and Task hosts (``project_artifact``,
``task_evidence``) are in the contract and the table; their screens come with Steps 04–07.

Moving or resizing a placement changes the layout only: nothing is evaluated, no cache is touched (WL-T22,
S02-R-13). Every write has an idempotency key or an expected version.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException

from auto_ontology.server import tenancy

from . import instances, registry, store
from .schemas import PlacementIn, PlacementPatch

# the legacy tile type a canonical renderer kind places like (custom.default_size)
TILE_TYPE = {
    "kpi": "kpis",
    "line": "line",
    "bar": "bars",
    "columns": "columns",
    "donut": "donut",
    "waterfall": "waterfall",
    "table": "table",
    "stacked": "stacked",
    "heatmap": "heatmap",
    "forecast": "forecast",
    "insight": "table",
    "evidence": "table",
    "comparison": "bars",
}


def _public(r: dict[str, Any]) -> dict[str, Any]:
    return {
        k: r[k]
        for k in (
            "placement_id",
            "instance_id",
            "host_kind",
            "host_ref",
            "tile_key",
            "layout",
            "density",
            "version",
            "created_at",
            "updated_at",
        )
    }


def create(tenant: tenancy.Tenant, uid: str, body: PlacementIn) -> dict[str, Any]:
    from auto_ontology.server.packs import custom  # noqa: PLC0415

    tid = tenant.tenant_id
    inst = instances.get(tid, uid, body.instance_id)
    if "dashboard" not in inst["definition"]["allowed_placements"]:
        raise HTTPException(422, "This widget cannot be placed on a dashboard.")
    st = registry.state(tid, inst["logical_id"])
    if st and st["retired"]:
        raise HTTPException(409, "This widget was retired: it cannot be placed again.")
    req = store.sha256(
        {
            "instance": body.instance_id,
            "host": [body.host_kind, body.host_ref],
            "density": body.density,
        }
    )
    existing = store.q(
        "SELECT * FROM widget_placement WHERE tenant_id=%s AND created_by=%s AND idempotency_key=%s",
        (tid, uid, body.idempotency_key),
        one=True,
    )
    if existing:
        if existing["request_hash"] != req:
            raise HTTPException(
                409, "This idempotency key was already used for a different placement."
            )
        return {**_public(existing), "idempotent_replay": True}
    dash_id = int(body.host_ref)
    with custom._conn(None) as c:  # noqa: SLF001 — the dashboard's own store: it must be the person's own
        from psycopg.rows import dict_row  # noqa: PLC0415

        c.row_factory = dict_row
        custom._fetch(c, tenant, uid, dash_id, write=True)  # noqa: SLF001 — 404/403 unless it is yours
    pid, key = str(uuid.uuid4()), uuid.uuid4().hex[:12]
    with store.tx() as cur:
        cur.execute(
            "INSERT INTO widget_placement (tenant_id, placement_id, instance_id, host_kind, host_ref, tile_key, "
            "density, created_by, idempotency_key, request_hash) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "RETURNING *",
            (
                tid,
                pid,
                body.instance_id,
                body.host_kind,
                body.host_ref,
                key,
                body.density,
                uid,
                body.idempotency_key,
                req,
            ),
        )
    kind = TILE_TYPE.get(inst["definition"]["visualization"], "table")
    tile = {
        "source": "widget",
        "key": key,
        "placement_id": pid,
        "instance_id": body.instance_id,
        "logical_id": inst["logical_id"],
        "title": inst.get("title") or inst["definition"]["display_name"],
    }

    def fn(r: dict[str, Any]) -> tuple[str, bool, list[dict[str, Any]]]:
        if len(r["tiles"]) >= custom.MAX_TILES:
            raise HTTPException(
                422, f"A dashboard holds at most {custom.MAX_TILES} tiles."
            )
        return (
            r["title"],
            r["shared"],
            [*r["tiles"], custom.at_bottom(r["tiles"], tile, kind)],
        )

    try:
        summary = custom.change(tenant, uid, dash_id, fn)
    except Exception:
        store.q(
            "DELETE FROM widget_placement WHERE tenant_id=%s AND placement_id=%s",
            (tid, pid),
        )
        raise
    layout = next(
        (t.get("layout") for t in summary["tiles"] if t.get("key") == key), None
    )
    out = store.q(
        "UPDATE widget_placement SET layout=%s WHERE tenant_id=%s AND placement_id=%s RETURNING *",
        (store.j(layout) if layout else None, tid, pid),
        one=True,
    )
    return {**_public(out), "dashboard": summary}


def _own(tid: str, uid: str, pid: str) -> dict[str, Any]:
    r = store.q(
        "SELECT * FROM widget_placement WHERE tenant_id=%s AND placement_id=%s",
        (tid, pid),
        one=True,
    )
    if r is None or r["created_by"] != uid:
        raise HTTPException(404, "No such placement.")
    return r


def patch(
    tenant: tenancy.Tenant, uid: str, pid: str, body: PlacementPatch
) -> dict[str, Any]:
    """Move, resize or change the density of one placement (optimistic version). Layout only: no evaluation."""
    from auto_ontology.server.packs import custom  # noqa: PLC0415

    tid = tenant.tenant_id
    r = _own(tid, uid, pid)
    layout = body.layout.model_dump() if body.layout else r["layout"]
    if body.layout is not None:

        def fn(d: dict[str, Any]) -> tuple[str, bool, list[dict[str, Any]]]:
            try:
                tiles = custom.apply_layout(d["tiles"], {r["tile_key"]: layout})
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            return d["title"], d["shared"], tiles

        custom.change(tenant, uid, int(r["host_ref"]), fn)
    out = store.q(
        "UPDATE widget_placement SET layout=%s, density=%s, version=version+1, updated_at=now() "
        "WHERE tenant_id=%s AND placement_id=%s AND version=%s RETURNING *",
        (
            store.j(layout) if layout else None,
            body.density or r["density"],
            tid,
            pid,
            body.expected_version,
        ),
        one=True,
    )
    if out is None:
        raise HTTPException(
            409, "This placement was changed meanwhile: reload and try again."
        )
    return _public(out)


def remove(tenant: tenancy.Tenant, uid: str, pid: str) -> dict[str, Any]:
    from auto_ontology.server.packs import custom  # noqa: PLC0415

    tid = tenant.tenant_id
    r = _own(tid, uid, pid)

    def fn(d: dict[str, Any]) -> tuple[str, bool, list[dict[str, Any]]]:
        return (
            d["title"],
            d["shared"],
            [t for t in d["tiles"] if t.get("key") != r["tile_key"]],
        )

    try:
        custom.change(tenant, uid, int(r["host_ref"]), fn)
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
    store.q(
        "DELETE FROM widget_placement WHERE tenant_id=%s AND placement_id=%s",
        (tid, pid),
    )
    return {"removed": pid}


def list_for(
    tid: str, uid: str, host_kind: str | None = None, host_ref: str | None = None
) -> dict[str, Any]:
    sql = "SELECT * FROM widget_placement WHERE tenant_id=%s AND created_by=%s"
    args: list[Any] = [tid, uid]
    if host_kind:
        sql += " AND host_kind=%s"
        args.append(host_kind)
    if host_ref:
        sql += " AND host_ref=%s"
        args.append(host_ref)
    return {
        "placements": [_public(r) for r in store.q(sql + " ORDER BY created_at", args)]
    }


def sync_dashboard(
    tenant_id: str, uid: str, dash_id: int, tiles: list[dict[str, Any]]
) -> None:
    """Keep the placement rows in step with a dashboard the person changed through the dashboard routes (a moved tile's
    place, a removed tile). Layout only, never an evaluation."""
    keys = {t.get("key"): t for t in tiles if t.get("source") == "widget"}
    for p in store.q(
        "SELECT * FROM widget_placement WHERE tenant_id=%s AND host_kind='user_dashboard' AND "
        "host_ref=%s AND created_by=%s",
        (tenant_id, str(dash_id), uid),
    ):
        t = keys.get(p["tile_key"])
        if t is None:
            store.q(
                "DELETE FROM widget_placement WHERE tenant_id=%s AND placement_id=%s",
                (tenant_id, p["placement_id"]),
            )
        elif t.get("layout") and t["layout"] != p["layout"]:
            store.q(
                "UPDATE widget_placement SET layout=%s, version=version+1, updated_at=now() WHERE tenant_id=%s "
                "AND placement_id=%s",
                (store.j(t["layout"]), tenant_id, p["placement_id"]),
            )
