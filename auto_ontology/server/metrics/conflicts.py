"""Where another source defines a registered metric differently: reported, never resolved silently (spec 1.2).

Sources compared with the registry, for one organisation:

* ``module_definitions`` two modules ship the same metric id with different definitions;
* ``glossary``           the organisation's metric glossary (``glossary_sql``, e.g. ``demo_meta.metric_definition``)
                         names a different warehouse table or column for the metric;
* ``tile_tag``           a dashboard card is tagged with a metric id but is not that metric's registered card
                         (it shows another figure under the metric's name);
* ``missing_card``       a metric names a card (``shown_on``) the dashboards do not have;
* ``measure_file``       ``harness/measures/<tenant>.json`` differs from what the registry generates (a hand edit);
* ``invalid_definition`` a shipped or stored definition fails the registry's checks.

Each finding says what the source says, what the registry uses and why (``decided``, when a decision is recorded).
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from auto_ontology.server.metrics.registry import OrgMetrics

logger = logging.getLogger(__name__)

_QUALIFIED = re.compile(
    r"\b([a-z_][a-z0-9_]*)\.([a-z_][a-z0-9_]*)\.([a-z_][a-z0-9_]*)\b"
)
_SEGMENT = re.compile(r"SELECT\s+'([^']+)'(.*?)(?=UNION ALL|$)", re.S | re.I)
_LITERAL = re.compile(r"'([^']*)'")
_TOKEN = re.compile(r"\{\{\s*metric(?:_prev)?\s*:\s*([a-z_][a-z0-9_]*)\s*\}\}")


def kpi_cards(pack: dict[str, Any]) -> list[dict[str, Any]]:
    """Every headline card of the organisation's dashboards: dashboard, tile, label and the metric ids it names."""
    out = []
    for dash in pack.get("dashboards") or []:
        for tile in dash.get("tiles") or []:
            if tile.get("type") != "kpis" or not tile.get("sql"):
                continue
            for label, rest in _SEGMENT.findall(tile["sql"]):
                out.append(
                    {
                        "dashboard": dash.get("id"),
                        "tile": tile.get("id"),
                        "label": label,
                        "literals": [x for x in _LITERAL.findall(rest) if x],
                        "tokens": _TOKEN.findall(rest),
                    }
                )
    return out


def _card_key(c: dict[str, Any]) -> str:
    return f"{c['dashboard']}/{c['tile']}/{c['label']}"


def find(
    org: OrgMetrics,
    *,
    glossary: list[dict[str, Any]] | None = None,
    pack: dict[str, Any] | None = None,
    measure_file: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """The organisation's conflicts and notes. Sources not given are read (each one failing soft)."""
    from auto_ontology.server.metrics import measures as gen  # noqa: PLC0415
    from auto_ontology.server.metrics.registry import readable  # noqa: PLC0415

    tenant = org.tenant
    if pack is None or glossary is None:
        try:
            from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415

            pack = pack if pack is not None else D.pack_for(tenant)
            glossary = (
                glossary if glossary is not None else D.glossary_rows(tenant, pack)
            )
        except Exception:  # noqa: BLE001
            logger.warning(
                "dashboards or glossary unreadable for the conflict report",
                exc_info=True,
            )
            pack, glossary = pack or {}, glossary or []
    if measure_file is None:
        p = gen.OUT_DIR / f"{org.tenant_id}.json"
        measure_file = json.loads(p.read_text()) if p.exists() else {"measures": []}

    out: list[dict[str, Any]] = list(org.seed_conflicts)
    force = org.in_force()

    # the organisation's glossary
    for g in glossary or []:
        mid = str(g.get("metric_id") or "")
        v = force.get(mid)
        if v is None:
            continue
        m = v.metric
        refs = _QUALIFIED.findall(
            " ".join(str(g.get(k) or "") for k in ("numerator", "denominator"))
        )
        if not refs or m.derived:
            continue
        mine = set()
        for col in re.findall(r"[a-z_][a-z0-9_]*", f"{m.expression} {m.where or ''}"):
            src = org.physical(m, col)
            if src:
                mine.add(f"{src[0]}.{src[1]}")
        theirs = {".".join(r) for r in refs}
        if not theirs <= mine:
            out.append(
                {
                    "metric": mid,
                    "kind": "glossary",
                    "severity": "conflict",
                    "source": f"metric glossary, version {g.get('version')} ({g.get('status')}), owner {g.get('owner')}",
                    "says": f"{g.get('numerator')}"
                    + (f" ÷ {g.get('denominator')}" if g.get("denominator") else ""),
                    "registry_says": readable(org, m),
                    "chosen": m.decided
                    or "The registry's definition (version "
                    f"{v.version}) is used until the owner decides otherwise.",
                }
            )

    # the dashboards' headline cards
    cards = kpi_cards(pack or {})
    keys = {_card_key(c) for c in cards}
    for c in cards:
        tagged = {x for x in c["literals"] if x in force} | set(c["tokens"])
        for mid in sorted(tagged):
            if mid in c["tokens"] or _card_key(c) in force[mid].metric.shown_on:
                continue  # the card reads the metric itself, or is its registered card
            out.append(
                {
                    "metric": mid,
                    "kind": "tile_tag",
                    "severity": "note",
                    "source": f"dashboard card {_card_key(c)}",
                    "says": f"the card '{c['label']}' is tagged {mid} but shows another figure",
                    "registry_says": f"{force[mid].metric.name} is shown on "
                    f"{', '.join(force[mid].metric.shown_on) or 'no card'}",
                }
            )
    for mid, v in force.items():
        for s in v.metric.shown_on:
            dash = s.split("/")[0]
            if (
                any(d.get("id") == dash for d in (pack or {}).get("dashboards") or [])
                and s not in keys
            ):
                out.append(
                    {
                        "metric": mid,
                        "kind": "missing_card",
                        "severity": "conflict",
                        "source": s,
                        "says": "the dashboard has no such card",
                        "registry_says": f"{v.metric.name} names it",
                    }
                )

    # the measure file the verification gate falls back on
    want = {d["measure"]: d for d in gen.measure_dicts(org)}
    have = {d.get("measure"): d for d in (measure_file or {}).get("measures") or []}
    for mid in sorted(set(want) | set(have)):
        a, b = have.get(mid), want.get(mid)
        if a == b:
            continue
        keys_ = (
            "table",
            "value_column",
            "aggregation",
            "currency",
            "currency_column",
            "period_columns",
        )
        if a and b and all(a.get(k) == b.get(k) for k in keys_):
            continue  # only the wording of the source differs
        out.append(
            {
                "metric": mid,
                "kind": "measure_file",
                "severity": "conflict",
                "source": f"harness/measures/{org.tenant_id}.json",
                "says": json.dumps({k: (a or {}).get(k) for k in keys_})
                if a
                else "not in the file",
                "registry_says": json.dumps({k: (b or {}).get(k) for k in keys_})
                if b
                else "not a plain measure",
            }
        )
    return out
