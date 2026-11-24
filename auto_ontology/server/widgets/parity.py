"""Numeric and semantic parity of the legacy FP&A tiles against their widget adapters (Step 02 §13.2, WL-T09/T10).

For every MAPPED or MAPPED_SPLIT alias, the legacy tile is computed the way the old dashboard did
(``fpa/tiles.tiles``, same reader, same period and filters) and the canonical widget is evaluated through the registry
(``execute.evaluate``, published revision, the alias' default configuration). Equal means: the same number of rows and,
row by row, the same values in every field the legacy tile had (exact equality — both are rounded to the cent by the
same engine; the adapter only adds ``value_class``), and the same "nothing to show" outcome.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from auto_ontology.server import tenancy

from . import execute, migration, registry


def _legacy(
    tenant: tenancy.Tenant, uid: str, dash: str, cfg: dict[str, Any]
) -> dict[str, Any]:
    from fastapi import HTTPException  # noqa: PLC0415

    from auto_ontology.server.fpa import data, tiles  # noqa: PLC0415

    values = {
        "period": cfg.get("period", migration.DEFAULT_PERIOD.get(dash, "ytd")),
        "entity": cfg.get("entity", "all"),
        "unit": cfg.get("unit", "all"),
    }
    try:
        return {"ok": True, "out": tiles.tiles(tenant, uid, {"id": dash}, values)}
    except HTTPException as exc:
        return {"ok": False, "why": str(exc.detail)[:200]}
    except data.NeedsSetup as exc:
        return {"ok": False, "why": str(exc)[:200]}


# presentation text that may differ between two legacy dashboards showing the same figure (e.g. "· independent of the
# period" on the overview): reported as a presentation difference, never as a numeric one
TEXT_ONLY = ("sub", "label")


def _strip(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {k: v for k, v in r.items() if k not in ("value_class", *TEXT_ONLY)}
        for r in rows
    ]


def compare(
    tenant: tenancy.Tenant,
    uid: str,
    alias: dict[str, Any],
    cfg_over: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cfg = {**alias["default_config"], **(cfg_over or {})}
    dash, tile_id, row = (
        alias["legacy_dashboard"],
        alias["legacy_tile"],
        alias["legacy_row"],
    )
    st = registry.state(tenant.tenant_id, alias["logical_id"])
    rev = registry.published(st) if st else None
    res = (
        execute.evaluate(tenant, uid, alias["logical_id"], rev, cfg, use_cache=False)
        if rev
        else None
    )
    legacy = _legacy(tenant, uid, dash, cfg)
    out = {
        "alias_key": alias["alias_key"],
        "logical_id": alias["logical_id"],
        "config": cfg,
        "adapter_status": res.data_status if res else "NO_PUBLISHED_REVISION",
        "adapter_value_class": res.value_class if res else None,
        "adapter_reason": res.reason
        if res and res.data_status not in ("READY", "QUALIFIED")
        else None,
    }
    if not legacy["ok"]:
        out.update(
            {
                "legacy_status": "NOT_AVAILABLE",
                "legacy_reason": legacy["why"],
                "equal": bool(
                    res and res.data_status in ("NOT_READY", "EMPTY", "ACCESS_DENIED")
                ),
                "rows_compared": 0,
            }
        )
        return out
    tile = next((t for t in legacy["out"]["tiles"] if t["id"] == tile_id), None)
    lrows = (tile or {}).get("rows") or []
    if row:
        lrows = [r for r in lrows if r.get("metric_id") == row]
    text_diff = [
        {"field": k, "legacy": a.get(k), "adapter": b.get(k)}
        for a, b in zip(lrows, res.rows if res else [], strict=False)
        for k in TEXT_ONLY
        if a.get(k) != b.get(k)
    ]
    lrows, arows = _strip(lrows), (_strip(res.rows) if res else [])
    legacy_status = "ROWS" if lrows else "EMPTY"
    if not lrows:
        equal = (
            not arows
            and bool(res)
            and res.data_status in ("NOT_READY", "EMPTY", "ACCESS_DENIED")
        )
    else:
        equal = arows == lrows
    diffs = []
    if lrows and not equal:
        for i, (a, b) in enumerate(zip(lrows, arows, strict=False)):
            for k in a:
                if a.get(k) != b.get(k):
                    diffs.append(
                        {"row": i, "field": k, "legacy": a.get(k), "adapter": b.get(k)}
                    )
        if len(lrows) != len(arows):
            diffs.append(
                {
                    "row": None,
                    "field": "row_count",
                    "legacy": len(lrows),
                    "adapter": len(arows),
                }
            )
    out.update(
        {
            "legacy_status": legacy_status,
            "legacy_reason": (tile or {}).get("empty"),
            "equal": equal,
            "rows_compared": len(lrows),
            "differences": diffs[:10],
            "presentation_differences": text_diff[:5],
            "metric_versions": res.metric_versions if res else {},
            "actuals_cutoff": res.actuals_cutoff if res else None,
        }
    )
    return out


def report(tenant: tenancy.Tenant, uid: str) -> dict[str, Any]:
    rows = [
        compare(tenant, uid, a)
        for a in migration.alias_map()
        if a["legacy_source"] == "fpa_provider"
        and a["state"] in ("MAPPED", "MAPPED_SPLIT")
    ]
    return {
        "tenant_id": tenant.tenant_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "compared": len(rows),
        "equal": sum(1 for r in rows if r["equal"]),
        "with_figures": sum(1 for r in rows if r["rows_compared"]),
        "rows": rows,
    }
