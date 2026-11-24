"""Extract every source into immutable raw batches.

A batch is ``raw/<SRC>/<batch_id>/`` with one Parquet file per contracted table and a ``manifest.json``
written last (a directory without a manifest is an interrupted batch and is removed on the next run, which
makes ingestion resumable). Existing batches are never rewritten.

Modes
* incremental (default): SQLite tables by watermark (``changed_at`` > previous high-water mark); file sources
  by files not yet ingested (relative path + sha256). No change -> no batch (idempotent re-runs).
* full: a complete snapshot of every table; the canonical build reads the latest full batch per table plus the
  incremental batches after it, so a full re-ingest also captures deletions (used to revert DQ injections).
* downtime: the source is recorded as unavailable (a batch row with status ``source_unavailable``, no data).
"""

from __future__ import annotations

import csv
import json
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from .. import settings
from ..util import sha256_file, write_json


def raw_root(p: settings.Params) -> Path:
    return p.root / "raw"


def list_batches(p: settings.Params, sid: str | None = None) -> list[dict[str, Any]]:
    out = []
    root = raw_root(p)
    if not root.exists():
        return out
    for src_dir in sorted(root.iterdir()):
        if not src_dir.is_dir() or (sid and src_dir.name != sid):
            continue
        for b in sorted(src_dir.iterdir()):
            mf = b / "manifest.json"
            if mf.exists():
                out.append(json.loads(mf.read_text()))
    return sorted(out, key=lambda m: (m["source_id"], m["seq"]))


def _clean_partial(p: settings.Params) -> list[str]:
    removed = []
    root = raw_root(p)
    if root.exists():
        for src_dir in root.iterdir():
            for b in src_dir.iterdir() if src_dir.is_dir() else []:
                if b.is_dir() and not (b / "manifest.json").exists():
                    shutil.rmtree(b)
                    removed.append(str(b))
    return removed


def clock(p: settings.Params) -> str:
    """Simulated extraction clock: the published stage's high-water mark (deterministic)."""
    man = p.root / "generator_manifest.json"
    stage = "base"
    if man.exists():
        stages = json.loads(man.read_text()).get("stages", {})
        stage = "incremental" if "incremental" in stages else "base"
    from ..sources.publish import hwm  # noqa: PLC0415
    return hwm(p, stage)


# ------------------------------------------------------------------------------------------- readers
def _sqlite_rows(path: Path, table: str, wm: str | None) -> list[dict[str, Any]]:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        cols = [r[1] for r in con.execute(f"PRAGMA table_info({table})")]
        if not cols:
            return []
        if wm and "changed_at" in cols:
            cur = con.execute(f"SELECT * FROM {table} WHERE changed_at > ? ORDER BY 1", (wm,))
        else:
            cur = con.execute(f"SELECT * FROM {table}")
        return [dict(r) for r in cur]
    finally:
        con.close()


def _read_csv(f: Path) -> list[dict[str, Any]]:
    with open(f, newline="", encoding="utf-8") as fh:
        return [dict(r) for r in csv.DictReader(fh)]


def _read_xlsx(f: Path) -> list[dict[str, Any]]:
    from openpyxl import load_workbook  # noqa: PLC0415
    wb = load_workbook(f, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    if not rows:
        return []
    hdr = [str(h) for h in rows[0]]
    return [{h: (None if v is None else str(v)) for h, v in zip(hdr, r)} for r in rows[1:]]


def _read_parquet(f: Path) -> list[dict[str, Any]]:
    return pq.read_table(f).to_pylist()


def _mkt_rows(f: Path, table: str) -> list[dict[str, Any]]:
    d = json.loads(f.read_text())
    if f.parent.name == "decks":
        head = {k: d.get(k) for k in ("deck_id", "version", "scenario", "status", "purpose", "approved_at", "approved_by_persona",
                                      "effective_from", "as_of", "published_at")}
        if table == "deck":
            return [head]
        if table == "deck_point":
            return [{"deck_id": d["deck_id"], "version": d["version"], "series": x["series"], "period": x["period"], "value": x["value"],
                     "unit": x["unit"]} for x in d["points"]]
        return []
    meta = {"_snapshot_id": d["snapshot_id"], "_published_at": d["published_at"], "_snapshot_version": d["version"], "_snapshot_period": d["period"]}
    if table == "market_price":
        return [dict(meta, series_code=s["series_code"], unit=s["unit"], price_date=pt[0], value=pt[1]) for s in d["series"] for pt in s["points"]]
    if table == "fx_rate":
        return [dict(meta, series_code=s["series_code"], base_ccy=s["base_ccy"], quote_ccy=s["quote_ccy"], rate_type=s["rate_type"],
                     rate_date=pt[0], rate=pt[1]) for s in d["fx"] for pt in s["points"]]
    if table == "osp_adjustment":
        return [dict(meta, **x) for x in d["osp_adjustments"]]
    if table == "cpi":
        return [dict(meta, **x) for x in d["cpi"]]
    if table == "rate_curve":
        return [dict(meta, **x) for x in d["curve"]]
    return []


def _norm(rows: list[dict[str, Any]]) -> pa.Table:
    """Raw landing keeps source values but as strings for file sources (schema-on-read); SQLite keeps native types."""
    keys: dict[str, None] = {}
    for r in rows:
        keys.update(dict.fromkeys(r))
    return pa.Table.from_pylist([{k: r.get(k) for k in keys} for r in rows])


def _file_meta(f: Path) -> dict[str, Any]:
    mf = f.parent / "manifest.json"
    if mf.exists():
        m = json.loads(mf.read_text())
        return {"_delivered_at": m.get("delivered_at"), "_package_version": m.get("version")}
    return {}


# ------------------------------------------------------------------------------------------- extract
def extract_source(p: settings.Params, sid: str, full: bool = False, downtime: bool = False) -> dict[str, Any] | None:
    cfg = settings.sources()[sid]
    con = settings.contract(sid)
    prev = list_batches(p, sid)
    seq = (prev[-1]["seq"] + 1) if prev else 1
    batch_id = f"{sid}-B{seq:04d}"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    clk = clock(p)
    bdir = raw_root(p) / sid / batch_id
    if downtime:
        bdir.mkdir(parents=True, exist_ok=False)
        man = {"source_id": sid, "batch_id": batch_id, "seq": seq, "mode": "none", "status": "source_unavailable", "extracted_at": clk,
               "ingested_at": now, "schema_version": con["schema_version"], "tables": {}, "row_counts": {}, "checksum": None,
               "high_water_mark": (prev[-1]["high_water_mark"] if prev else None), "effective_period": None, "files": []}
        write_json(bdir / "manifest.json", man)
        return man
    good = [b for b in prev if b["status"] == "committed"]
    mode = "full" if full or not good else "incremental"
    src_path = p.path(cfg["path"])
    tables: dict[str, list[dict[str, Any]]] = {}
    files_used: list[dict[str, str]] = []
    hwm_new: str | None = None
    table_hwm: dict[str, str] = {}
    if cfg["kind"] in ("sqlite", "doc_store"):
        db = src_path if cfg["kind"] == "sqlite" else p.path(cfg["meta"])
        for t in con["tables"]:
            old_wm = None if mode == "full" else max((b.get("table_hwm", {}).get(t) or "" for b in good), default=None)
            rows = _sqlite_rows(db, t, old_wm or None)
            if rows:
                tables[t] = rows
                mx = max(str(r.get("changed_at") or "") for r in rows)
                table_hwm[t] = mx
                hwm_new = max(hwm_new or "", mx)
        if cfg["kind"] == "doc_store" and "documents" in tables:
            for r in tables["documents"]:
                f = src_path / r["file_path"]
                r["_file_sha256"] = sha256_file(f) if f.exists() else None
                files_used.append({"path": r["file_path"], "sha256": r["_file_sha256"] or ""})
        hwm_new = hwm_new or (good[-1]["high_water_mark"] if good and mode == "incremental" else None)
    else:
        seen = set()
        if mode == "incremental":
            for b in good:
                for f in b.get("files", []):
                    seen.add((f["path"], f["sha256"]))
        for t, spec in con["tables"].items():
            rows: list[dict[str, Any]] = []
            for f in sorted(src_path.glob(spec["files"])):
                rel = str(f.relative_to(src_path))
                sha = sha256_file(f)
                if (rel, sha) in seen:
                    continue
                if spec["reader"] == "parquet":
                    rs = _read_parquet(f)
                elif spec["reader"] == "csv":
                    rs = _read_csv(f)
                elif spec["reader"] == "xlsx":
                    rs = _read_xlsx(f)
                else:
                    rs = _mkt_rows(f, t)
                meta = _file_meta(f)
                for r in rs:
                    r.update(meta)
                    r["_file"] = rel
                rows.extend(rs)
                if (rel, sha) not in {(x["path"], x["sha256"]) for x in files_used}:
                    files_used.append({"path": rel, "sha256": sha})
            if rows:
                tables[t] = rows
        stamps = [r.get("_delivered_at") or r.get("_published_at") or r.get("recorded_at") or "" for rs in tables.values() for r in rs]
        stamps = [str(s) for s in stamps if s]
        hwm_new = max(stamps) if stamps else (good[-1]["high_water_mark"] if good else None)
    if not tables:
        return None
    tmp = bdir.with_name(batch_id + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    counts, sums = {}, {}
    eff_lo, eff_hi = None, None
    for t, rows in tables.items():
        for i, r in enumerate(rows):
            r["_batch_id"] = batch_id
            r["_row_no"] = i + 1
        if cfg["kind"] not in ("sqlite", "doc_store"):
            rows = [{k: (None if v is None else str(v)) for k, v in r.items()} for r in rows]
        f = tmp / f"{t}.parquet"
        pq.write_table(_norm(rows), f)
        counts[t] = len(rows)
        sums[t] = sha256_file(f)
        eff = con["tables"][t].get("effective_date")
        col = eff.split("..")[0] if eff and "." not in eff.split("..")[0] else None
        if col:
            vals = [str(r[col])[:7] for r in rows if r.get(col)]
            if vals:
                eff_lo = min(eff_lo or vals[0], min(vals))
                eff_hi = max(eff_hi or vals[0], max(vals))
    from ..util import sha256_text, stable_json  # noqa: PLC0415
    man = {"source_id": sid, "batch_id": batch_id, "seq": seq, "mode": mode, "status": "committed", "extracted_at": clk, "ingested_at": now,
           "schema_version": con["schema_version"], "tables": sums, "row_counts": counts, "checksum": sha256_text(stable_json(sums)),
           "high_water_mark": hwm_new, "table_hwm": table_hwm, "effective_period": f"{eff_lo}..{eff_hi}" if eff_lo else None, "files": files_used}
    write_json(tmp / "manifest.json", man)
    tmp.rename(bdir)
    return man


def ingest(p: settings.Params, only: list[str] | None = None, full: bool = False, downtime: list[str] | None = None) -> dict[str, Any]:
    if not p.root.exists() or not (p.root / settings.TENANT_MARKER).exists():
        raise SystemExit(f"no seeded {settings.NAMESPACE} tenant at {p.root}; run seed first")
    removed = _clean_partial(p)
    res: dict[str, Any] = {"removed_partial": removed, "batches": {}}
    for sid in settings.sources():
        if only and sid not in only:
            continue
        m = extract_source(p, sid, full=full, downtime=sid in (downtime or []))
        res["batches"][sid] = None if m is None else {k: m[k] for k in ("batch_id", "mode", "status", "row_counts", "high_water_mark")}
    return res


def verify_batches(p: settings.Params) -> list[dict[str, Any]]:
    """Recompute every committed batch's table checksums against its manifest (immutability check)."""
    bad = []
    for m in list_batches(p):
        bdir = raw_root(p) / m["source_id"] / m["batch_id"]
        for t, s in m["tables"].items():
            f = bdir / f"{t}.parquet"
            if not f.exists() or sha256_file(f) != s:
                bad.append({"batch_id": m["batch_id"], "table": t})
    return bad
