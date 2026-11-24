"""Deterministic, reversible DQ injections (config/dq_injections.yaml).

``apply`` changes one source inside the NEG-DEMO runtime, re-ingests that source in full, rebuilds the canonical
layer and validates; ``revert`` restores the source exactly, re-ingests in full and validates again (baseline).
State needed to revert is kept in ``<root>/injections.json``.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .. import settings
from ..util import sha256_text, write_json
from . import canonical, extract
from .validate import injection_expectations, validate

STATE = "injections.json"


def _state(p: settings.Params) -> dict[str, Any]:
    f = p.root / STATE
    return json.loads(f.read_text()) if f.exists() else {}


def _save(p: settings.Params, st: dict[str, Any]) -> None:
    write_json(p.root / STATE, st)


def _ts(p: settings.Params) -> str:
    return f"{p.as_of.isoformat()}T07:00:00Z"


def _erp(p: settings.Params) -> sqlite3.Connection:
    return sqlite3.connect(p.path(settings.sources()["SRC-ERP"]["path"]))


def _post_erp(p: settings.Params, bukrs: str, budat: date, lines: list[tuple[str, str, float, str | None]], tag: str) -> dict[str, Any]:
    """Insert a balanced document (and update the TB as the ERP would). lines: (hkont, shkzg, amount, kostl)."""
    con = _erp(p)
    try:
        waers, = con.execute("SELECT waers FROM t001 WHERE bukrs = ?", (bukrs,)).fetchone()
        rate = {"AED": round(1 / 3.6725, 8)}.get(waers, 1.0)
        belnr = "9" + sha256_text(tag)[:9].upper()
        belnr = "".join(c if c.isdigit() else str(ord(c) % 10) for c in belnr)
        ts = _ts(p)
        tb_before = [list(r) for r in con.execute("SELECT * FROM tb_balances WHERE bukrs = ? AND gjahr = ? AND monat = ?", (bukrs, budat.year, budat.month))]
        con.execute("INSERT INTO bkpf (bukrs, belnr, gjahr, monat, budat, bldat, blart, waers, xblnr, bktxt, cpudt, usnam, changed_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (bukrs, belnr, budat.year, budat.month, budat.isoformat(), budat.isoformat(), "SA", waers,
                                                       tag, "DQ injection (demo)", ts, "SYS-INJECT", ts))
        for i, (hk, sk, amt, kostl) in enumerate(lines, start=1):
            usd = round(amt * rate, 2)
            con.execute("INSERT INTO bseg (bukrs, belnr, gjahr, buzei, hkont, shkzg, wrbtr, waers, dmbtr, hwaer, dmbe2, kursf, kostl, zuonr, changed_at) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (bukrs, belnr, budat.year, i, hk, sk, amt, waers, amt, waers, usd, rate, kostl, tag, ts))
            row = con.execute("SELECT debit_lc, credit_lc, debit_usd, credit_usd, line_count FROM tb_balances WHERE bukrs=? AND gjahr=? AND monat=? AND hkont=?",
                              (bukrs, budat.year, budat.month, hk)).fetchone() or (0.0, 0.0, 0.0, 0.0, 0)
            dl, cl, du, cu, n = row
            if sk == "S":
                dl, du = dl + amt, du + usd
            else:
                cl, cu = cl + amt, cu + usd
            con.execute("INSERT OR REPLACE INTO tb_balances VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (bukrs, budat.year, budat.month, hk, waers, round(dl, 2), round(cl, 2), round(du, 2), round(cu, 2), n + 1, ts))
        con.commit()
        return {"bukrs": bukrs, "belnr": belnr, "gjahr": budat.year, "monat": budat.month, "tb_before": tb_before}
    finally:
        con.close()


def _unpost_erp(p: settings.Params, s: dict[str, Any]) -> None:
    con = _erp(p)
    try:
        con.execute("DELETE FROM bseg WHERE bukrs=? AND belnr=? AND gjahr=?", (s["bukrs"], s["belnr"], s["gjahr"]))
        con.execute("DELETE FROM bkpf WHERE bukrs=? AND belnr=? AND gjahr=?", (s["bukrs"], s["belnr"], s["gjahr"]))
        con.execute("DELETE FROM tb_balances WHERE bukrs=? AND gjahr=? AND monat=?", (s["bukrs"], s["gjahr"], s["monat"]))
        n = len(s["tb_before"][0]) if s["tb_before"] else 11
        con.executemany(f"INSERT INTO tb_balances VALUES ({','.join('?' * n)})", [tuple(r) for r in s["tb_before"]])
        con.commit()
    finally:
        con.close()


def _withhold(p: settings.Params, sid: str, paths: list[Path]) -> list[list[str]]:
    moved = []
    hold = p.root / "withheld" / sid
    for f in paths:
        rel = f.relative_to(p.root)
        dst = hold / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(f), str(dst))
        moved.append([str(rel), str(dst.relative_to(p.root))])
    return moved


def _restore(p: settings.Params, moved: list[list[str]]) -> None:
    for src, dst in moved:
        (p.root / src).parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p.root / dst), str(p.root / src))


def predict_missing_fx(p: settings.Params, lo: date, hi: date) -> int:
    con = canonical.connect(p)
    try:
        dates = {r[0] for r in con.execute("SELECT rate_date FROM canon.fact_fx_rate WHERE ccy = 'EUR' AND rate_type = 'M'").fetchall()}
        dates = {d for d in dates if not (lo <= d <= hi)}
        lines = con.execute("SELECT posting_date FROM canon.fact_gl_line WHERE txn_ccy = 'EUR'").fetchall()
    finally:
        con.close()
    return sum(1 for (d,) in lines if not any((d - timedelta(days=k)) in dates for k in range(4)))


def apply(p: settings.Params, case: str) -> dict[str, Any]:
    cases = injection_expectations()
    if case not in cases:
        raise SystemExit(f"unknown case {case!r}; choose one of {sorted(cases)}")
    st = _state(p)
    if case in st:
        raise SystemExit(f"{case} is already applied; revert it first")
    sid = cases[case]["source"]
    info: dict[str, Any] = {"source": sid}
    expect = dict(cases[case]["expect"])
    if case == "unmapped_account":
        info["doc"] = _post_erp(p, "1500", p.as_of - timedelta(days=3), [("699999", "S", 10000.0, None), ("200100", "H", 10000.0, None)], "INJ-UNMAPPED")
    elif case == "out_of_period_gl_line":
        info["doc"] = _post_erp(p, "1000", date(2026, 9, 29), [("530200", "S", 25000.0, "0010000300"), ("200100", "H", 25000.0, None)],
                                "INJ-OUT-OF-PERIOD")
    elif case == "duplicate_vendor_invoice":
        con = sqlite3.connect(p.path(settings.sources()["SRC-PROC"]["path"]))
        con.row_factory = sqlite3.Row
        r = dict(con.execute("SELECT * FROM vendor_invoices WHERE gr_no IS NOT NULL AND invoice_date LIKE '2026-10-%' ORDER BY invoice_doc LIMIT 1").fetchone())
        r["invoice_doc"], r["changed_at"], r["status"] = "VI-9999001", _ts(p), "posted"
        con.execute(f"INSERT INTO vendor_invoices ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", tuple(r.values()))
        con.commit()
        con.close()
        info["invoice_doc"] = "VI-9999001"
        info["copied_vendor_ref"] = r["vendor_invoice_ref"]
    elif case == "stale_hr_extract":
        root = p.path(settings.sources()["SRC-HR"]["path"])
        info["moved"] = _withhold(p, sid, sorted(d for d in root.iterdir() if d.is_dir() and d.name > "2026-08"))
    elif case == "stale_commodity_deck":
        root = p.path(settings.sources()["SRC-MKT"]["path"])
        info["moved"] = _withhold(p, sid, [root / "decks" / "PD27-BASE_v2.json"])
    elif case == "missing_fx_rate":
        lo, hi = date(2026, 10, 5), date(2026, 10, 16)
        expect["DQ-FX-MISSING"] = predict_missing_fx(p, lo, hi)
        expect["DQ-REC-R03"] = 1  # the dated-rate reconciliation cannot verify those lines either
        root = p.path(settings.sources()["SRC-MKT"]["path"]) / "daily" / "2026-10"
        latest = sorted(root.glob("mkt_2026-10_v*.json"), key=lambda f: int(f.stem.split("_v")[-1]))[-1]
        snap = json.loads(latest.read_text())
        ver = snap["version"] + 1
        for s in snap["fx"]:
            if s["base_ccy"] == "EUR":
                s["points"] = [pt for pt in s["points"] if not (lo.isoformat() <= pt[0] <= hi.isoformat())]
        snap.update(version=ver, snapshot_id=f"MKT-2026-10-v{ver}", published_at=_ts(p))
        f = root / f"mkt_2026-10_v{ver}.json"
        write_json(f, snap)
        info["file"] = str(f.relative_to(p.root))
    st[case] = {"info": info, "expect": expect}
    _save(p, st)
    res = _reprocess(p, sid)
    return {"case": case, "applied": info, "expected": expect, "observed": res["summary"]["exception_counts"],
            "matches_expectation": res["summary"]["exception_counts"] == expect}


def revert(p: settings.Params, case: str) -> dict[str, Any]:
    st = _state(p)
    if case not in st:
        raise SystemExit(f"{case} is not applied")
    info = st[case]["info"]
    sid = info["source"]
    if st[case].get("source_restored"):
        pass  # an earlier revert restored the source but could not finish reprocessing; only reprocess
    elif case in ("unmapped_account", "out_of_period_gl_line"):
        _unpost_erp(p, info["doc"])
    elif case == "duplicate_vendor_invoice":
        con = sqlite3.connect(p.path(settings.sources()["SRC-PROC"]["path"]))
        con.execute("DELETE FROM vendor_invoices WHERE invoice_doc = ?", (info["invoice_doc"],))
        con.commit()
        con.close()
    elif case in ("stale_hr_extract", "stale_commodity_deck"):
        _restore(p, info["moved"])
    elif case == "missing_fx_rate":
        (p.root / info["file"]).unlink()
    st[case]["source_restored"] = True
    _save(p, st)
    res = _reprocess(p, sid)
    del st[case]
    _save(p, st)
    return {"case": case, "reverted": True, "baseline_clean": res["summary"]["baseline_clean"], "observed": res["summary"]["exception_counts"]}


def _reprocess(p: settings.Params, sid: str) -> dict[str, Any]:
    extract.ingest(p, only=[sid], full=True)
    canonical.build(p)
    return validate(p, p.root / "reports" / "validation_latest.json", fixtures=False)
