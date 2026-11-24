"""Legacy tile → canonical widget alias map, shadow layout import and parity (Step 02 S2-A, S2-G; §10.3–10.4).

**Generated from the code, never typed**: the legacy FP&A tiles are read from ``fpa/tiles.py`` (``TILES``, and the
KPI rows of each composite ``kpis`` tile by parsing its ``BUILD`` functions), the SQL pack tiles from the pack content
and module dashboards. Only the *destination* of each legacy tile id is a decision, written once in
:data:`TILE_TARGET`; tests fail when a legacy tile has no destination or a destination names a view the adapter does
not serve.

Identity (§10.4, S02-R-03): a legacy tile is keyed ``module + provider + legacy_dashboard + tile_id`` (+ the KPI row
for a composite ``kpis`` tile), because tile ids such as ``kpis``, ``revenue_path`` or ``ebitda_by_unit`` repeat
across dashboards. The canonical side is ``logical_id + default_config``. A composite ``kpis`` tile is split into one
FIN-01 instance per KPI row — there is no ambiguous global "kpis" widget.

States: MAPPED (an adapter serves it; parity-tested), MAPPED_SPLIT (one row of a composite ``kpis`` tile),
MAPPED_CORRECTED (an adapter serves it on purpose differently: the legacy figure had a defect the new provider fixes;
not parity-tested against it, the reason is beside the mapping), RESERVED
(the destination is a reserved catalog entry, not built in Step 02), PACK_TILE_UNCHANGED (an SQL pack tile, kept as it
is in P0), MIGRATION_REQUIRED (a personal AI/chat/OpenUI tile: kept private, never promoted).

Run ``python -m auto_ontology.server.widgets.migration`` to regenerate
``docs/widgets/LEGACY_FP_AND_A_WIDGET_MAPPING.md`` and its JSON evidence.
"""

from __future__ import annotations

import ast
import functools
import json
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[3]
TILES_PY = ROOT / "auto_ontology" / "server" / "fpa" / "tiles.py"
FPA_MODULE = "budgeting_fpa"
FPA_PROVIDER = "fpa"
LEGACY_FPA_DASHBOARDS = (
    "fpa-overview",
    "planning",
    "budget-control",
    "actuals-variance",
    "peer-benchmarking",
)

# The destination of each legacy FP&A tile id (the decision; §10.2 presentation inventory).
TILE_TARGET: dict[str, tuple[str, dict[str, Any], str]] = {
    "revenue_path": ("FIN-02", {"view": "revenue_path"}, "MAPPED"),
    "ebitda_path": ("FIN-02", {"view": "ebitda_path"}, "MAPPED"),
    "cash_path": ("FIN-02", {"view": "cash_path"}, "MAPPED"),
    "revenue_months": ("FIN-02", {"view": "revenue_months"}, "MAPPED"),
    "ebitda_months": ("FIN-02", {"view": "ebitda_months"}, "MAPPED"),
    "ebitda_bridge": ("FIN-03", {"view": "ebitda_bridge"}, "MAPPED"),
    "open_cases": ("FIN-03", {"view": "open_cases"}, "MAPPED"),
    "ebitda_by_unit": ("FIN-04", {"view": "ebitda_by_unit"}, "MAPPED"),
    "available_by_unit": ("FIN-04", {"view": "available_by_unit"}, "MAPPED"),
    # the legacy tile ran saved scenarios on the newest working draft, keyed by name, over 12 forward months; PLAN-03
    # now runs each scenario's own frozen baseline, keyed by id, over the fiscal year (Scenario Simulation spec 01
    # SR-01/SR-11): a deliberate correction, so it is not parity-tested against the legacy figures
    "scenario_ebitda": ("PLAN-03", {}, "MAPPED_CORRECTED"),
    "budget_use": ("CTRL-01", {}, "RESERVED"),
    "utilisation": ("CTRL-01", {}, "RESERVED"),
    "exceptions": ("CTRL-02", {}, "RESERVED"),
    "target_gaps": ("PLAN-05", {}, "RESERVED"),
    "vs_median": ("PEER-01", {}, "RESERVED"),
    "kpi_table": ("PEER-01", {}, "RESERVED"),
}
# KPI rows of the peer dashboard belong to the reserved peer widget, not to FIN-01
PEER_KPIS = ("peers", "reviewed", "kpis_ok", "peer_year")
# the legacy window each dashboard opens with (tiles.DEFAULT_PERIOD); planning runs on its own fixed window
DEFAULT_PERIOD = {"planning": "next12", "peer-benchmarking": "fy"}


# ----------------------------------------------------------------------------------------------- reading the code


@functools.lru_cache(maxsize=1)
def _tiles_ast() -> ast.Module:
    return ast.parse(TILES_PY.read_text())


def _functions() -> dict[str, ast.FunctionDef]:
    return {n.name: n for n in _tiles_ast().body if isinstance(n, ast.FunctionDef)}


def _build_map() -> dict[str, str]:
    """``BUILD = {dashboard id: function}`` of fpa/tiles.py."""
    for n in _tiles_ast().body:
        target = (
            n.target
            if isinstance(n, ast.AnnAssign)
            else (n.targets[0] if isinstance(n, ast.Assign) else None)
        )
        if (
            isinstance(target, ast.Name)
            and target.id == "BUILD"
            and isinstance(n.value, ast.Dict)
        ):
            return {
                k.value: v.id
                for k, v in zip(n.value.keys, n.value.values, strict=True)
                if isinstance(k, ast.Constant) and isinstance(v, ast.Name)
            }
    raise RuntimeError("fpa/tiles.py has no BUILD map")


def _kpi_ids(
    fn: ast.FunctionDef, fns: dict[str, ast.FunctionDef], seen: set[str]
) -> list[tuple[int, str]]:
    """(line, metric id) of every headline figure a builder makes: ``_kpi(..., metric="x")`` and
    ``_flow_kpi(v, w, what, "x", line)``, following the module's own helper functions it calls."""
    out: list[tuple[int, str]] = []
    seen = seen | {fn.name}
    for node in ast.walk(fn):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        name = node.func.id
        if name == "_kpi":
            for kw in node.keywords:
                if kw.arg == "metric" and isinstance(kw.value, ast.Constant):
                    out.append((node.lineno, kw.value.value))
        elif (
            name == "_flow_kpi"
            and len(node.args) >= 4
            and isinstance(node.args[3], ast.Constant)
        ):
            out.append((node.lineno, node.args[3].value))
        elif (
            name in fns
            and name not in seen
            and name.startswith("_")
            and name not in ("_tile", "_err")
        ):
            out += _kpi_ids(fns[name], fns, seen)
    return out


@functools.lru_cache(maxsize=1)
def _kpis_by_dashboard() -> dict[str, tuple[str, ...]]:
    fns = _functions()
    out = {}
    for dash, fn in _build_map().items():
        ids = [m for _, m in sorted(_kpi_ids(fns[fn], fns, set()))]
        out[dash] = tuple(dict.fromkeys(ids))
    return out


def kpi_rows() -> dict[str, list[str]]:
    """KPI metric id -> the legacy dashboards whose ``kpis`` tile computes it (generated from fpa/tiles.py)."""
    out: dict[str, list[str]] = {}
    for dash in LEGACY_FPA_DASHBOARDS:
        for m in _kpis_by_dashboard().get(dash, ()):
            out.setdefault(m, []).append(dash)
    return out


def legacy_fpa_tiles() -> dict[str, list[tuple[str, str, str]]]:
    from auto_ontology.server.fpa import tiles  # noqa: PLC0415

    return {d: list(tiles.TILES[d]) for d in LEGACY_FPA_DASHBOARDS}


def pack_tiles() -> list[dict[str, Any]]:
    """Every SQL pack tile: the pack content files and the module dashboards (module folders)."""
    out = []
    for p in sorted(
        (ROOT / "auto_ontology" / "server" / "packs" / "content").glob("*.yaml")
    ):
        pack = yaml.safe_load(p.read_text()) or {}
        for d in pack.get("dashboards") or []:
            for t in d.get("tiles") or []:
                out.append(
                    {
                        "source": "pack_content",
                        "module": p.stem,
                        "dashboard": d.get("id"),
                        "tile": t.get("id"),
                        "type": t.get("type"),
                        "title": t.get("title"),
                    }
                )
    for p in sorted((ROOT / "modules").glob("*/dashboards/*.yaml")):
        d = yaml.safe_load(p.read_text()) or {}
        for t in d.get("tiles") or []:
            out.append(
                {
                    "source": "module_dashboard",
                    "module": p.parts[-3],
                    "dashboard": d.get("id") or p.stem,
                    "tile": t.get("id"),
                    "type": t.get("type"),
                    "title": t.get("title"),
                }
            )
    return out


# ----------------------------------------------------------------------------------------------- the alias map


def alias_key(module: str, provider: str, dash: str, tile: str, row: str = "") -> str:
    return ":".join(x for x in (module, provider, dash, tile, row) if x)


def alias_map() -> list[dict[str, Any]]:
    """Every legacy tile (and every KPI row of a composite ``kpis`` tile) with its canonical destination."""
    out: list[dict[str, Any]] = []
    kpis = _kpis_by_dashboard()
    for dash, tl in legacy_fpa_tiles().items():
        period = DEFAULT_PERIOD.get(dash, "ytd")
        for tile_id, ty, title in tl:
            base = {
                "legacy_source": "fpa_provider",
                "module": FPA_MODULE,
                "provider": FPA_PROVIDER,
                "legacy_dashboard": dash,
                "legacy_tile": tile_id,
                "legacy_type": ty,
                "legacy_title": title,
            }
            if tile_id == "kpis":
                for m in kpis.get(dash, ()):
                    peer = m in PEER_KPIS
                    out.append(
                        {
                            **base,
                            "legacy_row": m,
                            "alias_key": alias_key(
                                FPA_MODULE, FPA_PROVIDER, dash, tile_id, m
                            ),
                            "logical_id": "PEER-01" if peer else "FIN-01",
                            "default_config": {}
                            if peer
                            else {
                                "kpi": m,
                                "period": period if period != "next12" else "ytd",
                            },
                            "state": "RESERVED" if peer else "MAPPED_SPLIT",
                        }
                    )
                continue
            target = TILE_TARGET.get(tile_id)
            if target is None:
                out.append(
                    {
                        **base,
                        "legacy_row": "",
                        "alias_key": alias_key(FPA_MODULE, FPA_PROVIDER, dash, tile_id),
                        "logical_id": None,
                        "default_config": {},
                        "state": "UNMAPPED",
                    }
                )
                continue
            lid, cfg, state = target
            cfg = {
                **cfg,
                **(
                    {"period": period}
                    if state == "MAPPED" and period in ("month", "qtd", "ytd", "year")
                    else {}
                ),
            }
            out.append(
                {
                    **base,
                    "legacy_row": "",
                    "alias_key": alias_key(FPA_MODULE, FPA_PROVIDER, dash, tile_id),
                    "logical_id": lid,
                    "default_config": cfg,
                    "state": state,
                }
            )
    for t in pack_tiles():
        out.append(
            {
                "legacy_source": t["source"],
                "module": t["module"],
                "provider": "sql",
                "legacy_dashboard": t["dashboard"],
                "legacy_tile": t["tile"],
                "legacy_type": t["type"],
                "legacy_title": t["title"],
                "legacy_row": "",
                "alias_key": alias_key(
                    t["module"], "sql", str(t["dashboard"]), str(t["tile"])
                ),
                "logical_id": None,
                "default_config": {},
                "state": "PACK_TILE_UNCHANGED",
            }
        )
    return out


def resolve(dash: str, tile: str, row: str = "") -> dict[str, Any] | None:
    """The canonical destination of one legacy FP&A tile (deterministic; None when unknown)."""
    key = alias_key(FPA_MODULE, FPA_PROVIDER, dash, tile, row)
    return next((a for a in alias_map() if a["alias_key"] == key), None)


def collisions() -> dict[str, list[str]]:
    """Legacy tile ids used on more than one dashboard (the reason the key is namespaced)."""
    seen: dict[str, list[str]] = {}
    for a in alias_map():
        if a["legacy_source"] == "fpa_provider" and not a["legacy_row"]:
            seen.setdefault(a["legacy_tile"], []).append(a["legacy_dashboard"])
        if a["legacy_tile"] == "kpis" and a["legacy_row"]:
            seen.setdefault("kpis", [])
            if a["legacy_dashboard"] not in seen["kpis"]:
                seen["kpis"].append(a["legacy_dashboard"])
    return {k: v for k, v in seen.items() if len(v) > 1}


def dedup_groups() -> list[dict[str, Any]]:
    """Legacy tiles that become ONE canonical configuration (same logical id and view): the parity tests prove each
    group's legacy tiles give the same rows before they are treated as equivalent."""
    groups: dict[str, list[str]] = {}
    for a in alias_map():
        if a["state"] in ("MAPPED", "MAPPED_SPLIT"):
            cfg = {k: v for k, v in a["default_config"].items() if k != "period"}
            groups.setdefault(
                f"{a['logical_id']} {json.dumps(cfg, sort_keys=True)}", []
            ).append(a["alias_key"])
    return [{"canonical": k, "legacy": v} for k, v in groups.items() if len(v) > 1]


# ----------------------------------------------------------------------------------------------- shadow import (S2-G)


def shadow_import(
    tenant_id: str,
    actor: str,
    *,
    apply: bool = False,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    """Map the FP&A tiles placed on the organisation's personal dashboards (``user_dashboard``) onto canonical widgets.

    Read-only on the dashboards: nothing in ``user_dashboard`` changes (shadow mode, M1). ``apply`` records the
    organisation's alias rows in ``widget_legacy_alias`` (idempotent) and one audit event; it never creates
    instances, never changes a layout and never promotes an AI or chat tile."""
    from auto_ontology.server.packs import custom  # noqa: PLC0415

    from . import store  # noqa: PLC0415

    with custom._conn(None) as c:  # noqa: SLF001 — the custom dashboards' own connection (creates its table if new)
        rows = c.execute(
            "SELECT id, owner_id, shared, title, tiles FROM user_dashboard WHERE tenant_id=%s ORDER BY id",
            (tenant_id,),
        ).fetchall()
    amap = {a["alias_key"]: a for a in alias_map()}
    report: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    for dash_id, owner, shared, title, tiles_ in rows:
        for t in tiles_ or []:
            src = t.get("source")
            entry: dict[str, Any] = {
                "user_dashboard": dash_id,
                "dashboard_title": title,
                "owner": owner,
                "shared": shared,
                "tile_key": t.get("key"),
                "source": src,
            }
            if src == "pack" and t.get("dashboard_id") in LEGACY_FPA_DASHBOARDS:
                if t.get("tile_id") == "kpis":
                    parts = [
                        amap[k]
                        for k in amap
                        if k.startswith(
                            alias_key(
                                FPA_MODULE, FPA_PROVIDER, t["dashboard_id"], "kpis"
                            )
                            + ":"
                        )
                    ]
                    entry.update(
                        {
                            "state": "MAPPED_SPLIT",
                            "targets": [
                                {
                                    "logical_id": p["logical_id"],
                                    "config": p["default_config"],
                                    "state": p["state"],
                                }
                                for p in parts
                            ],
                        }
                    )
                else:
                    a = amap.get(
                        alias_key(
                            FPA_MODULE,
                            FPA_PROVIDER,
                            t["dashboard_id"],
                            t.get("tile_id", ""),
                        )
                    )
                    entry.update(
                        {
                            "state": a["state"] if a else "UNMAPPED",
                            "targets": [
                                {
                                    "logical_id": a["logical_id"],
                                    "config": a["default_config"],
                                    "state": a["state"],
                                }
                            ]
                            if a
                            else [],
                        }
                    )
            elif src == "pack":
                entry.update({"state": "PACK_TILE_UNCHANGED", "targets": []})
            elif src == "widget":
                entry.update(
                    {
                        "state": "ALREADY_WIDGET",
                        "targets": [{"instance_id": t.get("instance_id")}],
                    }
                )
            else:
                # AI, chat, forecast and OpenUI tiles stay the person's own: never promoted to the catalog (§10.4)
                entry.update({"state": "MIGRATION_REQUIRED", "targets": []})
            counts[entry["state"]] = counts.get(entry["state"], 0) + 1
            report.append(entry)
    written = 0
    if apply:
        with store.tx() as cur:
            for a in alias_map():
                if a["legacy_source"] != "fpa_provider":
                    continue
                written += cur.execute(
                    "INSERT INTO widget_legacy_alias (tenant_id, legacy_source, legacy_dash_id, legacy_tile_id, "
                    "legacy_row_key, logical_id, revision, default_config, mapping_state, alias_key, created_by) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                    (
                        tenant_id,
                        a["legacy_source"],
                        a["legacy_dashboard"],
                        a["legacy_tile"],
                        a["legacy_row"],
                        a["logical_id"],
                        1
                        if a["logical_id"] and a["state"].startswith("MAPPED")
                        else None,
                        store.j(a["default_config"]),
                        a["state"],
                        a["alias_key"],
                        actor,
                    ),
                ).rowcount
            store.audit(
                cur,
                tenant_id,
                "legacy_alias_import",
                actor_id=actor,
                object_ref="widget_legacy_alias",
                reason="shadow import of the legacy FP&A alias map",
                payload={
                    "aliases_written": written,
                    "placements_seen": len(report),
                    "counts": counts,
                },
                idempotency_key=idempotency_key,
            )
    return {
        "mode": "applied" if apply else "dry_run",
        "dashboards_scanned": len(rows),
        "placements": report,
        "counts": counts,
        "aliases_written": written,
        "user_dashboards_changed": 0,
    }


# ----------------------------------------------------------------------------------------------- the document


def document() -> str:
    am = alias_map()
    fpa = [a for a in am if a["legacy_source"] == "fpa_provider"]
    packs = [a for a in am if a["legacy_source"] != "fpa_provider"]
    by_state: dict[str, int] = {}
    for a in am:
        by_state[a["state"]] = by_state.get(a["state"], 0) + 1
    lines = [
        "# Legacy Budgeting & FP&A tiles → canonical widgets (Step 02 S2-A)",
        "",
        "**Generated** by `python -m auto_ontology.server.widgets.migration` from the code (`fpa/tiles.py` TILES and the",
        "KPI rows parsed from its BUILD functions; the SQL pack tiles of `packs/content/` and `modules/*/dashboards/`).",
        "Do not edit by hand. Evidence: [`legacy_alias_map.json`](evidence/legacy_alias_map.json).",
        "",
        "Key: `module:provider:legacy_dashboard:tile[:kpi row]` (tile ids repeat across dashboards, so the key is",
        "namespaced; S02-R-03). A composite `kpis` tile is split into one FIN-01 instance per KPI row.",
        "",
        "Counts: " + ", ".join(f"{k} {v}" for k, v in sorted(by_state.items())),
        "",
        "## Legacy FP&A provider tiles",
        "",
        "| Alias key | Legacy tile | Type | → Widget | Default config | State |",
        "|---|---|---|---|---|---|",
    ]
    for a in fpa:
        cfg = ", ".join(f"{k}={v}" for k, v in a["default_config"].items()) or "—"
        lines.append(
            f"| `{a['alias_key']}` | {a['legacy_title']}{' · ' + a['legacy_row'] if a['legacy_row'] else ''} "
            f"| {a['legacy_type']} | {a['logical_id'] or '—'} | {cfg} | {a['state']} |"
        )
    lines += [
        "",
        "## Repeated legacy tile ids (collisions resolved by the namespaced key)",
        "",
    ]
    for k, v in sorted(collisions().items()):
        lines.append(f"- `{k}` on {', '.join(v)}")
    lines += [
        "",
        "## Deduplicated to one canonical configuration (equivalence proven by the parity tests)",
        "",
    ]
    for g in dedup_groups():
        lines.append(
            f"- {g['canonical']} ← " + ", ".join(f"`{x}`" for x in g["legacy"])
        )
    lines += [
        "",
        "## SQL pack tiles (kept unchanged in P0)",
        "",
        "These tiles are SQL over each organisation's own warehouse (metric tokens compiled by the metric",
        "registry). They are not FP&A tiles and keep rendering through `PackDashboard`; wrapping them as",
        "registry definitions is NOT DONE in Step 02 (out of P0 scope).",
        "",
        "| Alias key | Title | Type | State |",
        "|---|---|---|---|",
    ]
    for a in packs:
        lines.append(
            f"| `{a['alias_key']}` | {a['legacy_title'] or ''} | {a['legacy_type']} | {a['state']} |"
        )
    lines += [
        "",
        "## Consumers and routes",
        "",
        "Legacy routes `/dashboards/planning`, `/dashboards/budget-control`, `/dashboards/actuals-variance` and",
        "`/dashboards/peer-benchmarking` stay as they are (the `LegacyFpaGate` retired notice while",
        "`FF_LEGACY_FPA_UI` is off; the old screens with it on). Redirects that carry a legacy link's filters to",
        "the canonical widget (S02-R-12) are NOT DONE in Step 02: the canonical destination of each tile is this",
        "map; the redirect itself belongs with the new dashboard pages (Step 08). Personal dashboards that hold",
        "FP&A tiles are mapped in shadow mode by `POST /api/widgets/migrations/legacy-import` (no change to them).",
        "Consumer inventory of the legacy module: `docs/migration/FPA_LEGACY_DEPENDENCY_MAP.md`.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:  # pragma: no cover — a maintenance command
    out = ROOT / "docs" / "widgets"
    (out / "evidence").mkdir(parents=True, exist_ok=True)
    (out / "LEGACY_FP_AND_A_WIDGET_MAPPING.md").write_text(document())
    (out / "evidence" / "legacy_alias_map.json").write_text(
        json.dumps(
            {
                "aliases": alias_map(),
                "collisions": collisions(),
                "dedup_groups": dedup_groups(),
            },
            indent=1,
        )
        + "\n"
    )
    print(f"wrote {len(alias_map())} aliases", file=sys.stderr)


if __name__ == "__main__":  # pragma: no cover
    main()
