"""NEG-DEMO data CLI (offline; starts no application).

    python -m data_demo.nerava.cli sources
    python -m data_demo.nerava.cli seed --profile demo --seed 20261113 --as-of 2026-11-13
    python -m data_demo.nerava.cli ingest --all
    python -m data_demo.nerava.cli publish --stage incremental      # late/revised + incremental source changes
    python -m data_demo.nerava.cli build                             # canonical layer (ingest runs it too)
    python -m data_demo.nerava.cli validate --report reports/validation.json
    python -m data_demo.nerava.cli inspect --source SRC-ERP --table bseg --limit 10
    python -m data_demo.nerava.cli reconcile --period 2026-10 --scope upstream
    python -m data_demo.nerava.cli scenario --id OCT_2026_EBITDA
    python -m data_demo.nerava.cli scenario --id BRENT_DECKS_2027
    python -m data_demo.nerava.cli metrics --period 2026-10
    python -m data_demo.nerava.cli inject --case duplicate_vendor_invoice   (and --revert <case>)
    python -m data_demo.nerava.cli pipeline                          # seed -> ingest -> publish incremental -> ingest -> validate
    python -m data_demo.nerava.cli reset --tenant NEG-DEMO --confirm-demo-only
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

from . import settings


def _p(a: argparse.Namespace) -> settings.Params:
    return settings.make_params(a.profile, a.seed, a.as_of, a.runtime)


def _print(obj: Any) -> None:
    print(json.dumps(obj, indent=2, default=str))


def cmd_sources(a: argparse.Namespace) -> None:
    p = _p(a)
    out = []
    for sid, cfg in settings.sources().items():
        con = settings.contract(sid)
        path = p.path(cfg["path"])
        out.append({"source_id": sid, "name": cfg["name"], "owner": cfg["owner"], "kind": cfg["kind"], "cadence": cfg["cadence"],
                    "freshness_sla_hours": cfg["freshness_sla_hours"], "tables": list(con["tables"]), "path": str(path), "exists": path.exists()})
    _print(out)


def cmd_seed(a: argparse.Namespace) -> None:
    from .sources.publish import publish  # noqa: PLC0415
    p = _p(a)
    t0 = time.time()
    man = p.root / "generator_manifest.json"
    if man.exists() and not a.force:
        m = json.loads(man.read_text())
        if m.get("params") == p.key() and "base" in m.get("stages", {}):
            _print({"status": "already seeded (same parameters); use --force to re-publish", "root": str(p.root)})
            return
    r = publish(p, "base", only=a.source)
    _print({"status": "seeded", "root": str(p.root), "seconds": round(time.time() - t0, 1), "sources": r["sources"],
            "calibration": {k: v for k, v in r["calibration"].items() if k != "result"}})


def cmd_publish(a: argparse.Namespace) -> None:
    from .sources.publish import publish  # noqa: PLC0415
    p = _p(a)
    r = publish(p, a.stage, only=a.source)
    _print({"stage": a.stage, "sources": r["sources"], "revisions": r["revisions"]})


def cmd_ingest(a: argparse.Namespace) -> None:
    from .pipeline import canonical, extract  # noqa: PLC0415
    p = _p(a)
    only = None if a.all else a.source
    r = extract.ingest(p, only=only, full=a.full, downtime=a.downtime)
    b = canonical.build(p)
    _print({"batches": r["batches"], "removed_partial": r["removed_partial"], "warehouse": b["warehouse"],
            "canonical_tables": len(b["tables"]), "quarantine_rows": b["tables"].get("dq.quarantine", 0)})


def cmd_build(a: argparse.Namespace) -> None:
    from .pipeline import canonical  # noqa: PLC0415
    b = canonical.build(_p(a))
    _print(b)


def cmd_validate(a: argparse.Namespace) -> None:
    from .pipeline.validate import validate  # noqa: PLC0415
    p = _p(a)
    rep = a.report or str(p.root / "reports" / "validation.json")
    r = validate(p, rep)
    _print({"report": rep, "summary": r["summary"], "failed_rules": [x for x in r["rules"] if x["status"] == "fail"][:50],
            "fixtures": [{"fixture_id": f["fixture_id"], "status": f["status"]} for f in r["fixtures"]]})
    if r["summary"]["errors"] and a.strict:
        sys.exit(1)


def cmd_inspect(a: argparse.Namespace) -> None:
    p = _p(a)
    cfg = settings.sources()[a.source]
    con_ = settings.contract(a.source)
    if a.table not in con_["tables"]:
        raise SystemExit(f"{a.source} has no contracted table {a.table!r}; tables: {list(con_['tables'])}")
    spec = con_["tables"][a.table]
    info: dict[str, Any] = {"source_id": a.source, "table": a.table, "grain": spec["grain"], "primary_key": spec["primary_key"],
                            "dedup": spec["dedup"], "measures": spec.get("measures")}
    if cfg["kind"] in ("sqlite", "doc_store"):
        db = p.path(cfg["path"] if cfg["kind"] == "sqlite" else cfg["meta"])
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        c.row_factory = sqlite3.Row
        info["row_count"] = c.execute(f"SELECT count(*) FROM {a.table}").fetchone()[0]
        info["rows"] = [dict(r) for r in c.execute(f"SELECT * FROM {a.table} ORDER BY 1 LIMIT ?", (a.limit,))]
    else:
        files = sorted(p.path(cfg["path"]).glob(spec["files"]))
        info["files"] = len(files)
        if files:
            from .pipeline.extract import _mkt_rows, _read_csv, _read_parquet, _read_xlsx  # noqa: PLC0415
            f = files[-1]
            rd = spec["reader"]
            rows = _read_parquet(f) if rd == "parquet" else _read_csv(f) if rd == "csv" else _read_xlsx(f) if rd == "xlsx" else _mkt_rows(f, a.table)
            info["latest_file"] = str(f.relative_to(p.root))
            info["rows"] = rows[: a.limit]
    _print(info)


def cmd_reconcile(a: argparse.Namespace) -> None:
    from .pipeline.canonical import connect  # noqa: PLC0415
    from .pipeline.reconcile import reconcile, segment_summary  # noqa: PLC0415
    con = connect(_p(a))
    seg = {"upstream": "SEG-UP", "midstream": "SEG-MID", "downstream": "SEG-DOWN", "corporate": "SEG-CORP"}.get(a.scope or "", None)
    rec = reconcile(con, a.period, a.scope)
    _print({"period": a.period, "scope": a.scope, "ebitda_by_entity": segment_summary(con, a.period, seg),
            "reconciliations": [{k: r[k] for k in ("id", "name", "status", "violations", "sample")} for r in rec]})


def cmd_scenario(a: argparse.Namespace) -> None:
    from .analytics import fixtures as FX  # noqa: PLC0415
    from .analytics import scenario  # noqa: PLC0415
    from .analytics.bridge import TARGETS  # noqa: PLC0415
    from .pipeline.canonical import connect  # noqa: PLC0415
    con = connect(_p(a))
    if a.id == "OCT_2026_EBITDA":
        b = FX.bridge(con)
        _print({"scenario": a.id, "scope": "Upstream segment (NEG-002, -003, -007, -008, -010)", "period": "2026-10", "budget_version": "BUD-2026",
                "budget_fx_deck": "BUD26", "computed_usd_m": {k: round(v / 1e6, 3) for k, v in b.items()},
                "expected_usd_m": {k: v / 1e6 for k, v in TARGETS.items()},
                "within_tolerance": all(abs(b[k] - v) <= 1000 for k, v in TARGETS.items())})
    elif a.id == "BRENT_DECKS_2027":
        _print(scenario.run(con))
    else:
        raise SystemExit("scenario id must be OCT_2026_EBITDA or BRENT_DECKS_2027")


def cmd_metrics(a: argparse.Namespace) -> None:
    import yaml  # noqa: PLC0415
    from .pipeline.canonical import connect  # noqa: PLC0415
    from .pipeline.reconcile import run_sql  # noqa: PLC0415
    con = connect(_p(a))
    cat = yaml.safe_load((settings.CONFIG_DIR / "metrics.yaml").read_text())["metrics"]
    out = {}
    for m in cat:
        if a.id and m["id"] != a.id:
            continue
        params = {"period": a.period, "version": a.version, "deck": "LE26Q2", "since": "2026-06-12", "threshold": 5.0}
        cols, rows = run_sql(con, (settings.PKG_DIR / m["formula_ref"]).read_text(), params)
        out[m["id"]] = {"unit": m["unit"], "grain": m["grain"], "rows": [dict(zip(cols, map(lambda v: v if isinstance(v, (int, float, str, type(None))) else str(v), r)))
                                                                         for r in rows[: a.limit]]}
    _print(out)


def cmd_inject(a: argparse.Namespace) -> None:
    from .pipeline import inject  # noqa: PLC0415
    p = _p(a)
    _print(inject.revert(p, a.revert) if a.revert else inject.apply(p, a.case))


def cmd_pipeline(a: argparse.Namespace) -> None:
    from .pipeline import canonical, extract  # noqa: PLC0415
    from .pipeline.validate import validate  # noqa: PLC0415
    from .sources.publish import publish  # noqa: PLC0415
    from .world.build import World  # noqa: PLC0415
    p = _p(a)
    t = {}
    t0 = time.time()
    w = World(p)
    t["world_s"] = round(time.time() - t0, 1)
    t0 = time.time()
    publish(p, "base", world=w)
    t["seed_base_s"] = round(time.time() - t0, 1)
    t0 = time.time()
    extract.ingest(p)
    t["ingest_base_s"] = round(time.time() - t0, 1)
    t0 = time.time()
    publish(p, "incremental", world=w)
    t["publish_incremental_s"] = round(time.time() - t0, 1)
    t0 = time.time()
    extract.ingest(p)
    t["ingest_incremental_s"] = round(time.time() - t0, 1)
    t0 = time.time()
    canonical.build(p)
    t["canonical_s"] = round(time.time() - t0, 1)
    t0 = time.time()
    rep = str(p.root / "reports" / "validation.json")
    r = validate(p, rep)
    t["validate_s"] = round(time.time() - t0, 1)
    _print({"root": str(p.root), "timings": t, "report": rep, "summary": r["summary"],
            "failed_rules": [x for x in r["rules"] if x["status"] == "fail"][:40],
            "fixtures": [{"fixture_id": f["fixture_id"], "status": f["status"]} for f in r["fixtures"]]})


def cmd_reset(a: argparse.Namespace) -> None:
    root = settings.guarded_reset(_p(a), a.tenant, a.confirm_demo_only)
    _print({"reset": str(root)})


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="data_demo.nerava.cli", description="NEG-DEMO synthetic data (offline)")
    ap.add_argument("--profile", default="tiny", choices=["tiny", "demo", "load"])
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--as-of", dest="as_of", default=None)
    ap.add_argument("--runtime", default=None, help="runtime root (default data_demo/nerava/runtime or $NERAVA_RUNTIME)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sources")
    s.set_defaults(fn=cmd_sources)
    s = sub.add_parser("seed")
    s.add_argument("--source", action="append")
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_seed)
    s = sub.add_parser("publish")
    s.add_argument("--stage", choices=["base", "incremental"], default="incremental")
    s.add_argument("--source", action="append")
    s.set_defaults(fn=cmd_publish)
    s = sub.add_parser("ingest")
    s.add_argument("--all", action="store_true")
    s.add_argument("--source", action="append")
    s.add_argument("--full", action="store_true", help="full snapshot extraction")
    s.add_argument("--downtime", action="append", help="simulate an unavailable source (repeatable)")
    s.set_defaults(fn=cmd_ingest)
    s = sub.add_parser("build")
    s.set_defaults(fn=cmd_build)
    s = sub.add_parser("validate")
    s.add_argument("--report")
    s.add_argument("--strict", action="store_true")
    s.set_defaults(fn=cmd_validate)
    s = sub.add_parser("inspect")
    s.add_argument("--source", required=True)
    s.add_argument("--table", required=True)
    s.add_argument("--limit", type=int, default=10)
    s.set_defaults(fn=cmd_inspect)
    s = sub.add_parser("reconcile")
    s.add_argument("--period", default="2026-10")
    s.add_argument("--scope", default=None)
    s.set_defaults(fn=cmd_reconcile)
    s = sub.add_parser("scenario")
    s.add_argument("--id", required=True)
    s.set_defaults(fn=cmd_scenario)
    s = sub.add_parser("metrics")
    s.add_argument("--period", default="2026-10")
    s.add_argument("--version", default="BUD-2026")
    s.add_argument("--id", default=None)
    s.add_argument("--limit", type=int, default=20)
    s.set_defaults(fn=cmd_metrics)
    s = sub.add_parser("inject")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--case")
    g.add_argument("--revert")
    s.set_defaults(fn=cmd_inject)
    s = sub.add_parser("pipeline")
    s.set_defaults(fn=cmd_pipeline)
    s = sub.add_parser("reset")
    s.add_argument("--tenant", required=True)
    s.add_argument("--confirm-demo-only", dest="confirm_demo_only", action="store_true")
    s.set_defaults(fn=cmd_reset)
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()


__all__ = ["main", "Path"]
