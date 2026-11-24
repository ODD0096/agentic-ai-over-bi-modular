"""The metric registry as a widget provider (Step 02 S2-C; the ONLY metric authority is ``server/metrics``).

A registered metric is compiled by the registry's own compiler (``metrics/compiler.compile_sql``: the organisation's
binding, the approved version in force, never a draft) and run read-only through the tenant connector
(``packs/tenantdb.query``). Widgets never carry a formula of their own: FIN-01 uses this to reconcile a finance-view
KPI with the registered metric over the same window (S02-R-07); GOV-01 reads the registry's definitions.
"""

from __future__ import annotations

import hashlib
from datetime import date
from typing import Any

from auto_ontology.server.metrics import compiler, registry
from auto_ontology.server.packs import tenantdb


def value(
    tenant: Any,
    metric_id: str,
    start: str,
    end: str,
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The metric in force for [start, end] (ISO dates), with its version and the hash of the compiled statement."""
    org = registry.for_tenant(tenant)
    c = compiler.compile_sql(
        org,
        metric_id,
        start=date.fromisoformat(start),
        end=date.fromisoformat(end),
        filters=filters or {},
    )
    rows = tenantdb.query(tenant.catalog_database, c.sql, timeout_s=30, max_rows=10)
    v = rows[0].get("value") if rows else None
    return {
        "metric_id": metric_id,
        "version": c.version,
        "value": None if v is None else round(float(v), 2),
        "sql_hash": hashlib.sha256(c.sql.encode()).hexdigest()[:16],
    }


def in_force(tenant: Any) -> dict[str, Any]:
    """metric id -> the version in force (``registry.Version``)."""
    return registry.for_tenant(tenant).in_force()
