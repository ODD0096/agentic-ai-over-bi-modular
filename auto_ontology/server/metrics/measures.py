"""The verification gate's measure definitions (ADR-15), generated from the metric registry.

The Finance Verification Gate checks a figure against the one place its measure is authoritative: a warehouse table,
a value column and its aggregation (``auto_ontology/harness/measures.py``). Those definitions are now output of the
registry, not a second source: for every metric in force that is a plain ``sum(<column>)`` or ``count(*)`` of one
entity, the binding says which warehouse table and columns it is read from. A metric with a condition, a ratio, a
daily average or a formula has no single authoritative column and is left out (the gate then answers ``unknown``,
never ``verified``).

``harness/measures/<tenant_id>.json`` holds the same output for the shipped definitions, for review and offline use;
``python -m auto_ontology.server.metrics.measures`` writes it, and a test fails when it is stale.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from auto_ontology.server.metrics import lineage
from auto_ontology.server.metrics.registry import OrgMetrics

_SUM = re.compile(r"^\s*sum\(\s*([a-z_][a-z0-9_]*)\s*\)\s*$", re.I)
_COUNT = re.compile(r"^\s*count\(\s*\*\s*\)\s*$", re.I)
OUT_DIR = Path(__file__).resolve().parents[2] / "harness" / "measures"


def measure_dicts(org: OrgMetrics) -> list[dict[str, Any]]:
    """The measure definitions (as ``MeasureDefinition`` fields) of the organisation's metrics in force."""
    out = []
    for mid, v in sorted(org.in_force().items()):
        m = v.metric
        if m.derived or m.where or m.per_day or m.unit not in ("currency", "count"):
            continue
        s, c = _SUM.match(m.expression or ""), _COUNT.match(m.expression or "")
        if not (s and m.unit == "currency") and not (c and m.unit == "count"):
            continue
        w = org.binding_with(m.module)
        table = lineage.source_table(w, m.entity or "")
        if not table:
            continue
        value = "*"
        if s:
            src = lineage.source_column(w, m.entity or "", s.group(1))
            if not src or src[0] != table:
                continue
            value = src[1]
        period: list[str] = []
        dates: dict[str, str] = {}
        if m.time_column:
            src = lineage.source_column(w, m.entity or "", m.time_column)
            if not src or src[0] != table:
                continue
            period = [src[1]]
            if m.period_dates in ("month_start", "month_end"):
                dates = {src[1]: m.period_dates}
        cur_col = None
        if m.currency_column:
            src = lineage.source_column(w, m.entity or "", m.currency_column)
            if not src or src[0] != table:
                continue
            cur_col = src[1]
        d: dict[str, Any] = {
            "measure": mid,
            "database": org.tenant.catalog_database,
            "table": table,
            "value_column": value,
            "aggregation": "SUM" if s else "COUNT",
            "unit": m.unit,
            "entity": org.tenant.display_name,
            "period_columns": period,
            "source": (
                f"Metric registry: {m.name}, version {v.version} ({v.origin}, module {m.module}). "
                + " ".join(x for x in (m.source, m.decided or "") if x)
            )[:600],
        }
        if m.unit == "currency":
            d["currency"] = m.currency
            d["currency_column"] = cur_col
        if dates:
            d["period_dates"] = dates
        out.append({k: v for k, v in d.items() if v is not None})
    return out


def document(org: OrgMetrics) -> dict[str, Any]:
    return {"tenant_id": org.tenant_id, "measures": measure_dicts(org)}


def write(org: OrgMetrics, out_dir: Path = OUT_DIR) -> Path:
    path = out_dir / f"{org.tenant_id}.json"
    path.write_text(json.dumps(document(org), indent=2, ensure_ascii=False) + "\n")
    return path


def main() -> None:  # pragma: no cover — a maintenance command
    """Regenerate harness/measures/<tenant>.json from the shipped definitions of every organisation in the seed."""
    from auto_ontology.server import tenancy  # noqa: PLC0415
    from auto_ontology.server.metrics.registry import build  # noqa: PLC0415

    for t in tenancy.SEED:
        print(write(build(t, stored=[], store_state="ok", owners={})), file=sys.stderr)


if __name__ == "__main__":  # pragma: no cover
    main()
