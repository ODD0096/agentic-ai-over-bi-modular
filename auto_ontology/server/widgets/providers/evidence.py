"""GOV-01 Financial Evidence: the registered metrics in force, their version, owner and source tables.

Read from the metric registry (``server/metrics``) — no figure, no formula of the widget's own. The registry's lineage
helper finds simple source columns only; it does not prove row-to-document lineage for computed metrics, and the
result says so (§8.6).
"""

from __future__ import annotations

from typing import Any

from . import Ctx, Output, denied, not_ready

LINEAGE_LIMIT = (
    "Lineage reaches the warehouse tables of each metric; it does not prove row-to-document lineage for "
    "computed metrics (metrics/lineage.py)."
)


def versions(ctx: Ctx) -> dict[str, Any]:
    from auto_ontology.server.metrics import registry  # noqa: PLC0415

    org = registry.for_tenant(ctx.tenant)
    return {
        "metrics": {k: v.version for k, v in sorted(org.in_force().items())},
        "store": org.store_state,
    }


def run(ctx: Ctx) -> Output:
    from auto_ontology.server.fpa import scope as sc  # noqa: PLC0415
    from auto_ontology.server.metrics import registry  # noqa: PLC0415

    s = sc.of(ctx.tenant.tenant_id, ctx.user_id)
    if "fpa:read" not in s.perms:
        return denied("You do not have access to FP&A evidence.")
    org = registry.for_tenant(ctx.tenant)
    want = ctx.config.get("metrics", "all")
    ids = sorted(org.in_force()) if want == "all" else [want]
    rows, mv = [], {}
    for mid in ids:
        v = org.current(mid)
        if v is None:
            continue
        m = v.metric
        try:
            tables = org.source_tables(m)
        except Exception:  # noqa: BLE001 — lineage is best effort and says so
            tables = []
        rows.append(
            {
                "metric": m.name,
                "metric_id": mid,
                "version": v.version,
                "status": v.status,
                "owner": v.owner or v.approver or "",
                "unit": m.unit or "",
                "time_basis": m.time_basis or "",
                "source": ", ".join(tables) or "—",
            }
        )
        mv[mid] = v.version
    if not rows:
        return not_ready(
            "No registered metric is in force for this organisation (its module has no binding yet)."
        )
    return Output(
        data_status="READY",
        rows=rows,
        title="Financial evidence",
        subtitle="The registered definitions in force, with their version, owner and source tables.",
        render={
            "tile_type": "table",
            "format": "text",
            "span": 3,
            "columns": [
                {"key": "metric", "label": "Metric"},
                {"key": "version", "label": "Version"},
                {"key": "status", "label": "Status"},
                {"key": "owner", "label": "Owner"},
                {"key": "time_basis", "label": "Basis"},
                {"key": "source", "label": "Source"},
            ],
        },
        value_class="CALCULATED",
        series=[{"name": "definitions", "value_class": "CALCULATED"}],
        metric_versions=mv,
        limitations=[LINEAGE_LIMIT],
        evidence_refs=[
            {
                "kind": "registry",
                "ref": f"metrics:{ctx.tenant.tenant_id}",
                "label": f"Metric registry ({org.store_state})",
            }
        ],
        resolved_scope={"all": True, "note": "metric metadata, no scoped figures"},
    )
