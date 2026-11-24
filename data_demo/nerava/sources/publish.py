"""Publish the NEG world into nine independent source systems with native schemas, keys and formats.

Two stages per source:
* ``base``        — the state at the base high-water mark (D-1 06:00 UTC = 2026-11-12T06:00Z by default);
* ``incremental`` — everything entered after it up to the as-of 06:00 (new rows) plus late revisions of
                    rows that already existed (same primary key, newer ``changed_at``).
SQLite sources receive upserts; file sources receive new files (new drops/partitions/versions).
"""

from __future__ import annotations

import csv
import io
import json
import sqlite3
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable

import pyarrow as pa
import pyarrow.parquet as pq

from .. import settings
from ..util import month_end, months, period, sha256_file, sha256_text, stable_json, write_json
from ..world.build import World
from ..world.finance import version_checksum
from .documents import build_documents
from .native import JV_NATIVE, JV_PARTNER_NATIVE, PRODUCT_NATIVE, SERIES, UNIT_NATIVE, Native

STAGES = ("base", "incremental")


def hwm(p: settings.Params, stage: str) -> str:
    d = p.as_of - timedelta(days=1) if stage == "base" else p.as_of
    return f"{d.isoformat()}T06:00:00Z"


def iso(d: date, hh: int = 18, mm: int = 0) -> str:
    return f"{d.isoformat()}T{hh:02d}:{mm:02d}:00Z"


def amt(c: int | None) -> float | None:
    return None if c is None else round(c / 100.0, 2)


# ============================================================================== generic writers
class Table:
    def __init__(self, name: str, cols: list[tuple[str, str]], pk: list[str]):
        self.name, self.cols, self.pk = name, cols, pk
        self.final: list[dict[str, Any]] = []
        self.base_override: dict[tuple[Any, ...], dict[str, Any]] = {}
        self.derive: Callable[[str], list[dict[str, Any]]] | None = None

    def key(self, r: dict[str, Any]) -> tuple[Any, ...]:
        return tuple(r[k] for k in self.pk)

    def stage_rows(self, p: settings.Params, stage: str) -> list[dict[str, Any]]:
        if self.derive is not None:
            return self.derive(stage)
        h = hwm(p, "base")
        if stage == "final":
            return self.final
        out = []
        for r in self.final:
            k = self.key(r)
            if k in self.base_override:
                out.append(self.base_override[k])
            elif r["changed_at"] <= h:
                out.append(r)
        return out


def write_sqlite(path: Path, tables: list[Table], p: settings.Params, stage: str) -> dict[str, int]:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    counts = {}
    try:
        for t in tables:
            cols = ", ".join(f"{c} {ty}" for c, ty in t.cols)
            con.execute(f"CREATE TABLE IF NOT EXISTS {t.name} ({cols}, PRIMARY KEY ({', '.join(t.pk)}))")
            names = [c for c, _ in t.cols]
            sql = f"INSERT OR REPLACE INTO {t.name} ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})"
            if stage == "base":
                con.execute(f"DELETE FROM {t.name}")
                rows = t.stage_rows(p, "base")
            else:
                base = {t.key(r): r for r in t.stage_rows(p, "base")}
                final = t.stage_rows(p, "final")
                rows = [r for r in final if base.get(t.key(r)) != r]
            con.executemany(sql, [tuple(r.get(c) for c in names) for r in rows])
            counts[t.name] = len(rows)
        con.commit()
    finally:
        con.close()
    return counts


def write_parquet(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), path)


def write_csv(path: Path, rows: list[dict[str, Any]], cols: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = cols or (list(rows[0]) if rows else [])
    with open(path, "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=cols)
        wr.writeheader()
        for r in rows:
            wr.writerow({k: r.get(k) for k in cols})


def write_xlsx(path: Path, sheet: str, rows: list[dict[str, Any]]) -> None:
    from openpyxl import Workbook  # noqa: PLC0415
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    cols = list(rows[0]) if rows else []
    ws.append(cols)
    for r in rows:
        ws.append([r[c] for c in cols])
    wb.properties.creator = "Operator package (SYNTHETIC DEMO)"
    wb.save(path)


# ============================================================================== SRC-ERP
def erp_tables(w: World, nat: Native, extras: dict[str, Any]) -> list[Table]:
    p = w.p
    T: dict[str, Table] = {}
    def tb(name: str, cols: str, pk: str) -> Table:
        t = Table(name, [tuple(c.split(":")) for c in cols.split()], pk.split())  # type: ignore[misc]
        T[name] = t
        return t
    t001 = tb("t001", "bukrs:TEXT butxt:TEXT land1:TEXT waers:TEXT ktopl:TEXT changed_at:TEXT", "bukrs")
    for e in w.m["entity"]:
        t001.final.append({"bukrs": e["erp"], "butxt": e["name"], "land1": e["country"], "waers": e["ccy"], "ktopl": "NEGC",
                           "changed_at": "2023-01-02T08:00:00Z"})
    ska1 = tb("ska1", "saknr:TEXT txt50:TEXT xbilk:INTEGER ktopl:TEXT changed_at:TEXT", "saknr")
    for a in w.m["account"]:
        ska1.final.append({"saknr": a["erp"], "txt50": a["name"], "xbilk": int(a["kind"] == "BS"), "ktopl": "NEGC",
                           "changed_at": "2023-01-02T08:00:00Z"})
    csks = tb("csks", "kostl:TEXT bukrs:TEXT ktext:TEXT datab:TEXT datbi:TEXT changed_at:TEXT", "kostl")
    for c in w.m["cost_centre"]:
        csks.final.append({"kostl": c["erp"], "bukrs": nat.bukrs[c["entity"]], "ktext": c["name"][:40], "datab": "2018-01-01",
                           "datbi": "9999-12-31", "changed_at": "2023-01-02T08:00:00Z"})
    cepc = tb("cepc", "prctr:TEXT bukrs:TEXT ktext:TEXT changed_at:TEXT", "prctr")
    for pc in w.m["profit_centre"]:
        cepc.final.append({"prctr": pc["erp"], "bukrs": nat.bukrs[pc["entity"]], "ktext": pc["name"][:40], "changed_at": "2023-01-02T08:00:00Z"})
    mara = tb("mara", "matnr:TEXT maktx:TEXT meins:TEXT changed_at:TEXT", "matnr")
    for pr in w.m["product"]:
        mara.final.append({"matnr": PRODUCT_NATIVE[pr["id"]][0], "maktx": pr["name"], "meins": UNIT_NATIVE.get(pr["unit"], pr["unit"]),
                           "changed_at": "2023-01-02T08:00:00Z"})
    lfa1 = tb("lfa1", "lifnr:TEXT name1:TEXT land1:TEXT vbund:TEXT changed_at:TEXT", "lifnr")
    for s in w.m["supplier"]:
        lfa1.final.append({"lifnr": s["erp"], "name1": s["name"], "land1": s["country"], "vbund": None, "changed_at": "2023-01-02T08:00:00Z"})
    for e in w.m["entity"]:
        lfa1.final.append({"lifnr": f"IC{e['erp']}", "name1": f"{e['name']} (IC)", "land1": e["country"], "vbund": e["erp"],
                           "changed_at": "2023-01-02T08:00:00Z"})
    kna1 = tb("kna1", "kunnr:TEXT name1:TEXT land1:TEXT vbund:TEXT changed_at:TEXT", "kunnr")
    for c in w.m["customer"]:
        kna1.final.append({"kunnr": c["erp"], "name1": c["name"], "land1": c["country"],
                           "vbund": nat.bukrs[c["ic_entity"]] if c["ic_entity"] else None, "changed_at": "2023-01-02T08:00:00Z"})
    fp = tb("fiscal_periods", "gjahr:INTEGER monat:INTEGER period_start:TEXT period_end:TEXT changed_at:TEXT", "gjahr monat")
    for mo in months(date(p.history_start.year, 1, 1), date(2030, 12, 1)):
        fp.final.append({"gjahr": mo.year, "monat": mo.month, "period_start": mo.isoformat(), "period_end": month_end(mo).isoformat(),
                         "changed_at": "2023-01-02T08:00:00Z"})
    bkpf = tb("bkpf", "bukrs:TEXT belnr:TEXT gjahr:INTEGER monat:INTEGER budat:TEXT bldat:TEXT blart:TEXT waers:TEXT xblnr:TEXT "
                      "bktxt:TEXT cpudt:TEXT usnam:TEXT changed_at:TEXT", "bukrs belnr gjahr")
    bseg = tb("bseg", "bukrs:TEXT belnr:TEXT gjahr:INTEGER buzei:INTEGER hkont:TEXT shkzg:TEXT wrbtr:REAL waers:TEXT dmbtr:REAL "
                      "hwaer:TEXT dmbe2:REAL kursf:REAL kostl:TEXT prctr:TEXT vbund:TEXT lifnr:TEXT kunnr:TEXT projk:TEXT menge:REAL "
                      "meins:TEXT matnr:TEXT zuonr:TEXT changed_at:TEXT", "bukrs belnr gjahr buzei")
    for d in w.led.docs:
        bkpf.final.append({"bukrs": nat.bukrs[d["entity"]], "belnr": d["belnr"], "gjahr": d["year"], "monat": d["month"],
                           "budat": d["budat"].isoformat(), "bldat": d["bldat"].isoformat(), "blart": d["blart"], "waers": d["ccy"],
                           "xblnr": d["xblnr"], "bktxt": d["text"], "cpudt": iso(d["cpudt"]), "usnam": f"SYS-{d['src']}",
                           "changed_at": iso(d["cpudt"])})
    for x in w.led.lines:
        sgn = 1 if x["amt"] >= 0 else -1
        assert x["lc"] * sgn >= 0 and x["usd"] * sgn >= 0, x
        bseg.final.append({"bukrs": nat.bukrs[x["entity"]], "belnr": x["belnr"], "gjahr": x["year"], "buzei": x["buzei"],
                           "hkont": x["acct"], "shkzg": "S" if sgn > 0 else "H", "wrbtr": amt(abs(x["amt"])), "waers": x["ccy"],
                           "dmbtr": amt(abs(x["lc"])), "hwaer": x["lccy"], "dmbe2": amt(abs(x["usd"])), "kursf": x["rate"],
                           "kostl": nat.cc_erp.get(x["cc"]) if x["cc"] else None, "prctr": nat.pc_erp.get(x["pc"]) if x["pc"] else None,
                           "vbund": nat.bukrs[x["partner"]] if x["partner"] else None,
                           "lifnr": nat.sup_erp.get(x["vendor"]) if x["vendor"] else None,
                           "kunnr": nat.cus_erp.get(x["customer"]) if x["customer"] else None,
                           "projk": nat.wbs.get(x["wbs"]) if x["wbs"] else None, "menge": x["qty"],
                           "meins": UNIT_NATIVE.get(x["unit"], x["unit"]) if x["unit"] else None,
                           "matnr": PRODUCT_NATIVE[x["product"]][0] if x["product"] else None, "zuonr": x["zuonr"],
                           "changed_at": iso(x["cpudt"])})
    # Revision (incremental): a November direct invoice line was first posted to the wrong cost centre.
    nov = [r for r in bseg.final if r["bukrs"] == nat.bukrs["NEG-016"] and r["hkont"] == "530500" and r["changed_at"] <= hwm(p, "base")
           and r["changed_at"] >= f"{p.as_of.year}-{p.as_of.month:02d}-01"]
    if nov:
        r = nov[0]
        wrong = dict(r, kostl=nat.cc_erp["CC-NEG-016-SALES"])
        bseg.base_override[bseg.key(r)] = wrong
        r["changed_at"] = f"{(p.as_of - timedelta(days=1)).isoformat()}T20:15:00Z"
        extras["erp_revision"] = {"bukrs": r["bukrs"], "belnr": r["belnr"], "gjahr": r["gjahr"], "buzei": r["buzei"], "from_kostl": wrong["kostl"],
                                  "to_kostl": r["kostl"]}
    tbt = tb("tb_balances", "bukrs:TEXT gjahr:INTEGER monat:INTEGER hkont:TEXT hwaer:TEXT debit_lc:REAL credit_lc:REAL debit_usd:REAL "
                            "credit_usd:REAL line_count:INTEGER changed_at:TEXT", "bukrs gjahr monat hkont")
    def tb_derive(stage: str) -> list[dict[str, Any]]:
        rows = bseg.stage_rows(p, stage if stage != "final" else "final")
        agg: dict[tuple[Any, ...], list[Any]] = {}
        for r in rows:
            k = (r["bukrs"], r["gjahr"], _monat(bkpf_idx, r), r["hkont"])
            a = agg.setdefault(k, [r["hwaer"], 0, 0, 0, 0, 0, ""])
            lc, usd = round(r["dmbtr"] * 100), round(r["dmbe2"] * 100)
            if r["shkzg"] == "S":
                a[1] += lc
                a[3] += usd
            else:
                a[2] += lc
                a[4] += usd
            a[5] += 1
            a[6] = max(a[6], r["changed_at"])
        return [{"bukrs": k[0], "gjahr": k[1], "monat": k[2], "hkont": k[3], "hwaer": v[0], "debit_lc": amt(v[1]), "credit_lc": amt(v[2]),
                 "debit_usd": amt(v[3]), "credit_usd": amt(v[4]), "line_count": v[5], "changed_at": v[6]} for k, v in sorted(agg.items())]
    bkpf_idx = {(r["bukrs"], r["belnr"], r["gjahr"]): r["monat"] for r in bkpf.final}
    tbt.derive = tb_derive
    # Period status, close versions and close reconciliations.
    ps = tb("period_status", "gjahr:INTEGER monat:INTEGER status:TEXT closed_at:TEXT accepted_at:TEXT accepted_by_persona:TEXT "
                             "close_version:TEXT changed_at:TEXT", "gjahr monat")
    cv = tb("close_versions", "close_version:TEXT gjahr:INTEGER monat:INTEGER accepted_at:TEXT checksum:TEXT line_count:INTEGER "
                              "status:TEXT changed_at:TEXT", "close_version")
    for c in extras["close"]:
        y, m_ = int(c["period"][:4]), int(c["period"][5:])
        ps.final.append({"gjahr": y, "monat": m_, "status": "closed", "closed_at": c["closed_at"], "accepted_at": c["accepted_at"],
                         "accepted_by_persona": "PER-FIN-CTRL", "close_version": c["close_version"], "changed_at": c["accepted_at"]})
        cv.final.append({"close_version": c["close_version"], "gjahr": y, "monat": m_, "accepted_at": c["accepted_at"],
                         "checksum": c["checksum"], "line_count": c["line_count"], "status": "locked", "changed_at": c["accepted_at"]})
    ps.final.append({"gjahr": p.as_of.year, "monat": p.as_of.month, "status": "open", "closed_at": None, "accepted_at": None,
                     "accepted_by_persona": None, "close_version": None, "changed_at": f"{p.as_of.year}-{p.as_of.month:02d}-01T00:00:00Z"})
    cr = tb("close_reconciliations", "recon_id:TEXT gjahr:INTEGER monat:INTEGER bukrs:TEXT kind:TEXT partner_bukrs:TEXT difference_usd:REAL "
                                     "status:TEXT explanation:TEXT evidence_doc:TEXT changed_at:TEXT", "recon_id")
    for r in extras["recon"]:
        cr.final.append({"recon_id": r["recon_id"], "gjahr": int(r["period"][:4]), "monat": int(r["period"][5:]),
                         "bukrs": nat.bukrs[r["bukrs"]], "kind": r["kind"], "partner_bukrs": nat.bukrs[r["partner"]] if r["partner"] else None,
                         "difference_usd": amt(r["difference_c"]), "status": r["status"], "explanation": r["explanation"],
                         "evidence_doc": r["evidence_doc"], "changed_at": r["changed_at"]})
    # Plan versions, plan lines, targets and planning history (inert records).
    pv = tb("plan_versions", "version:TEXT kind:TEXT fiscal_year:INTEGER status:TEXT locked:INTEGER approved_at:TEXT approver_persona:TEXT "
                             "cutover:TEXT deck_id:TEXT checksum:TEXT row_count:INTEGER description:TEXT changed_at:TEXT", "version")
    pl = tb("plan_lines", "version:TEXT line_no:INTEGER bukrs:TEXT gjahr:INTEGER monat:INTEGER hkont:TEXT kostl:TEXT prctr:TEXT projk:TEXT "
                          "plan_ccy:TEXT amount_txn:REAL plan_rate:REAL amount_usd:REAL amount_lc:REAL hwaer:TEXT menge:REAL meins:TEXT "
                          "matnr:TEXT note:TEXT changed_at:TEXT", "version line_no")
    for v in extras["versions"]:
        rows = w.plans.get(v["version"], [])
        pv.final.append({"version": v["version"], "kind": v["kind"], "fiscal_year": v["year"], "status": v["status"],
                         "locked": int(v["locked"]), "approved_at": v["approved_at"], "approver_persona": v["approver"],
                         "cutover": v.get("cutover"), "deck_id": v["deck"], "checksum": version_checksum(rows) if rows else None,
                         "row_count": len(rows), "description": v["description"], "changed_at": v["changed_at"]})
        for i, r in enumerate(rows, start=1):
            pl.final.append({"version": v["version"], "line_no": i, "bukrs": nat.bukrs[r["entity"]], "gjahr": r["year"], "monat": r["month"],
                             "hkont": r["acct"], "kostl": nat.cc_erp.get(r["cc"]) if r["cc"] else None, "prctr": nat.pc_erp.get(r["pc"]),
                             "projk": nat.wbs.get(r["wbs"]) if r["wbs"] else None, "plan_ccy": r["ccy"], "amount_txn": amt(r["amt"]),
                             "plan_rate": r["rate"], "amount_usd": amt(r["usd"]), "amount_lc": amt(r["lc"]), "hwaer": r["lccy"],
                             "menge": r["qty"], "meins": UNIT_NATIVE.get(r["unit"], r["unit"]) if r["unit"] else None,
                             "matnr": PRODUCT_NATIVE[r["product"]][0] if r["product"] else None, "note": r.get("note"),
                             "changed_at": v["changed_at"]})
    tg = tb("plan_targets", "version:TEXT bukrs:TEXT metric:TEXT value:REAL unit:TEXT changed_at:TEXT", "version bukrs metric")
    for r in extras["targets"]:
        tg.final.append({"version": r["version"], "bukrs": nat.bukrs[r["entity"]], "metric": r["metric"], "value": r["value"],
                         "unit": r["unit"], "changed_at": r["changed_at"]})
    sb = tb("plan_submissions", "submission_id:TEXT version:TEXT kostl:TEXT seq:INTEGER submitted_at:TEXT status:TEXT reason:TEXT "
                                "owner_persona:TEXT reviewer_persona:TEXT changed_at:TEXT", "submission_id")
    for r in extras["submissions"]:
        sb.final.append({k: v for k, v in r.items() if k != "cc"} | {"kostl": nat.cc_erp[r["cc"]]})
    bt = tb("budget_transfers", "transfer_id:TEXT version:TEXT from_kostl:TEXT to_kostl:TEXT hkont:TEXT amount_usd:REAL status:TEXT "
                                "requested_at:TEXT decided_at:TEXT approver_persona:TEXT doa_rule:TEXT reason:TEXT changed_at:TEXT", "transfer_id")
    for r in extras["transfers"]:
        bt.final.append({k: v for k, v in r.items() if k not in ("from_cc", "to_cc", "amount_c")} |
                        {"from_kostl": nat.cc_erp[r["from_cc"]], "to_kostl": nat.cc_erp[r["to_cc"]], "amount_usd": amt(r["amount_c"])})
    vc = tb("variance_comments", "comment_id:TEXT gjahr:INTEGER monat:INTEGER bukrs:TEXT mgmt_line:TEXT kind:TEXT author_persona:TEXT "
                                 "comment_text:TEXT source_refs:TEXT generated_by:TEXT changed_at:TEXT", "comment_id")
    for r in extras["comments"]:
        vc.final.append({k: v for k, v in r.items() if k != "entity"} | {"bukrs": nat.bukrs[r["entity"]]})
    return list(T.values())


def _monat(idx: dict[tuple[Any, ...], int], r: dict[str, Any]) -> int:
    return idx[(r["bukrs"], r["belnr"], r["gjahr"])]


# ============================================================================== SRC-PROC
def proc_tables(w: World, nat: Native, extras: dict[str, Any]) -> list[Table]:
    p = w.p
    pr = w.proc
    out = []
    t = Table("suppliers", [("supplier_no", "TEXT"), ("name", "TEXT"), ("country", "TEXT"), ("currency", "TEXT"), ("category", "TEXT"),
                            ("status", "TEXT"), ("changed_at", "TEXT")], ["supplier_no"])
    for s in w.m["supplier"]:
        t.final.append({"supplier_no": s["proc"], "name": s["name"], "country": s["country"], "currency": s["ccy"], "category": s["category"],
                        "status": "active", "changed_at": "2023-01-05T08:00:00Z"})
    out.append(t)
    t = Table("purch_orgs", [("purch_org", "TEXT"), ("name", "TEXT"), ("country", "TEXT"), ("changed_at", "TEXT")], ["purch_org"])
    for e in w.m["entity"]:
        t.final.append({"purch_org": e["proc"], "name": f"Purchasing {e['name']}", "country": e["country"], "changed_at": "2023-01-05T08:00:00Z"})
    out.append(t)
    t = Table("requisitions", [("pr_no", "TEXT"), ("purch_org", "TEXT"), ("created_on", "TEXT"), ("description", "TEXT"), ("status", "TEXT"),
                               ("changed_at", "TEXT")], ["pr_no"])
    for r in pr.prs:
        t.final.append({"pr_no": r["pr_id"], "purch_org": nat.ent[r["entity"]]["proc"], "created_on": r["created"].isoformat(),
                        "description": r["text"], "status": r["status"], "changed_at": iso(r["created"], 9)})
    out.append(t)
    t = Table("purchase_orders", [("po_no", "TEXT"), ("pr_no", "TEXT"), ("purch_org", "TEXT"), ("supplier_no", "TEXT"), ("currency", "TEXT"),
                                  ("created_on", "TEXT"), ("doc_type", "TEXT"), ("description", "TEXT"), ("changed_at", "TEXT")], ["po_no"])
    for po in pr.pos:
        t.final.append({"po_no": po["po_id"], "pr_no": po["pr_id"], "purch_org": nat.ent[po["entity"]]["proc"],
                        "supplier_no": nat.sup_proc[po["supplier"]], "currency": po["ccy"], "created_on": po["created"].isoformat(),
                        "doc_type": "NB-OPEX" if po["kind"] == "opex" else "NB-CAPEX", "description": po["text"],
                        "changed_at": iso(po["created"], 10)})
    out.append(t)
    lines = Table("po_lines", [("po_no", "TEXT"), ("line_no", "INTEGER"), ("gl_account", "TEXT"), ("cost_object_type", "TEXT"),
                               ("cost_object", "TEXT"), ("net_value", "REAL"), ("currency", "TEXT"), ("final_delivery", "INTEGER"),
                               ("closed_on", "TEXT"), ("description", "TEXT"), ("changed_at", "TEXT")], ["po_no", "line_no"])
    for ln in pr.lines:
        lines.final.append({"po_no": ln["po_id"], "line_no": int(ln["po_line_id"][-2:]), "gl_account": ln["account"],
                            "cost_object_type": "WBS" if ln["wbs"] else "CC",
                            "cost_object": nat.wbs[ln["wbs"]] if ln["wbs"] else nat.cc_proc[ln["cc"]], "net_value": amt(ln["value_c"]),
                            "currency": ln["ccy"], "final_delivery": int(ln["final"]),
                            "closed_on": ln["closed_on"].isoformat() if ln["closed_on"] else None, "description": ln["text"],
                            "changed_at": iso(ln["changed_at"], 10)})
    # Revision (incremental): an open Q4 blanket order line was amended (+8%) on D-1.
    cand = [r for r in lines.final if not r["final_delivery"] and r["cost_object_type"] == "CC" and r["changed_at"] <= hwm(p, "base")]
    if cand:
        r = sorted(cand, key=lambda x: (x["po_no"], x["line_no"]))[0]
        lines.base_override[lines.key(r)] = dict(r)
        r["net_value"] = round(r["net_value"] * 1.08, 2)
        r["changed_at"] = f"{(p.as_of - timedelta(days=1)).isoformat()}T15:20:00Z"
        extras["proc_revision"] = {"po_no": r["po_no"], "line_no": r["line_no"], "from": lines.base_override[lines.key(r)]["net_value"],
                                   "to": r["net_value"]}
    out.append(lines)
    t = Table("goods_receipts", [("gr_no", "TEXT"), ("po_no", "TEXT"), ("line_no", "INTEGER"), ("gr_date", "TEXT"), ("amount", "REAL"),
                                 ("currency", "TEXT"), ("posted_at", "TEXT"), ("changed_at", "TEXT")], ["gr_no"])
    for g in pr.grs:
        t.final.append({"gr_no": g["gr_id"], "po_no": g["po_id"], "line_no": int(g["po_line_id"][-2:]), "gr_date": g["date"].isoformat(),
                        "amount": amt(g["amount_c"]), "currency": g["ccy"], "posted_at": iso(g["posted_at"], 7), "changed_at": iso(g["posted_at"], 7)})
    out.append(t)
    t = Table("vendor_invoices", [("invoice_doc", "TEXT"), ("supplier_no", "TEXT"), ("vendor_invoice_ref", "TEXT"), ("purch_org", "TEXT"),
                                  ("po_no", "TEXT"), ("line_no", "INTEGER"), ("gr_no", "TEXT"), ("invoice_date", "TEXT"), ("due_date", "TEXT"),
                                  ("amount", "REAL"), ("currency", "TEXT"), ("gl_account", "TEXT"), ("cost_object", "TEXT"), ("status", "TEXT"),
                                  ("changed_at", "TEXT")], ["invoice_doc"])
    for i in pr.invoices:
        t.final.append({"invoice_doc": i["inv_id"], "supplier_no": nat.sup_proc[i["supplier"]], "vendor_invoice_ref": i["vendor_ref"],
                        "purch_org": nat.ent[i["entity"]]["proc"], "po_no": i["po_id"],
                        "line_no": int(i["po_line_id"][-2:]) if i["po_line_id"] else None, "gr_no": i["gr_id"],
                        "invoice_date": i["date"].isoformat(), "due_date": i["due"].isoformat(), "amount": amt(i["amount_c"]),
                        "currency": i["ccy"], "gl_account": i["account"], "cost_object": nat.cc_proc[i["cc"]] if i["cc"] else None,
                        "status": "paid" if i.get("paid_on") else "posted", "changed_at": iso(i["paid_on"] if i.get("paid_on") else i["date"] + timedelta(days=1), 8)})
    out.append(t)
    t = Table("project_allocations", [("po_no", "TEXT"), ("line_no", "INTEGER"), ("afe_no", "TEXT"), ("wbs", "TEXT"), ("share", "REAL"),
                                      ("changed_at", "TEXT")], ["po_no", "line_no", "afe_no"])
    created = {po["po_id"]: po["created"] for po in pr.pos}
    for a in pr.alloc:
        po_no = a["po_line_id"][:-3]
        t.final.append({"po_no": po_no, "line_no": int(a["po_line_id"][-2:]), "afe_no": nat.afe[a["afe"]], "wbs": nat.wbs[a["wbs"]],
                        "share": a["share"], "changed_at": iso(created[po_no], 10)})
    out.append(t)
    snap = Table("commitment_snapshot", [("as_of", "TEXT"), ("po_no", "TEXT"), ("line_no", "INTEGER"), ("open_value", "REAL"),
                                         ("currency", "TEXT"), ("changed_at", "TEXT")], ["as_of", "po_no", "line_no"])
    def snap_for(which: str) -> list[dict[str, Any]]:
        lrows = lines.stage_rows(p, "base" if which == "base" else "final")
        cut = hwm(p, "base") if which == "base" else hwm(p, "incremental")
        got: dict[tuple[str, int], int] = defaultdict(int)
        for g in pr.grs:
            if iso(g["posted_at"], 7) <= cut:
                got[(g["po_id"], int(g["po_line_id"][-2:]))] += g["amount_c"]
        asof = (p.as_of - timedelta(days=1)) if which == "base" else p.as_of
        rows = []
        for r in lrows:
            open_c = 0 if r["final_delivery"] else max(0, round(r["net_value"] * 100) - got[(r["po_no"], r["line_no"])])
            if open_c:
                rows.append({"as_of": asof.isoformat(), "po_no": r["po_no"], "line_no": r["line_no"], "open_value": amt(open_c),
                             "currency": r["currency"], "changed_at": f"{asof.isoformat()}T05:00:00Z"})
        return rows
    def snap_derive(stage: str) -> list[dict[str, Any]]:
        return snap_for("base") if stage == "base" else snap_for("base") + snap_for("incremental")
    snap.derive = snap_derive
    out.append(snap)
    return out


# ============================================================================== SRC-CAPEX
def capex_tables(w: World, nat: Native, extras: dict[str, Any]) -> list[Table]:
    p, cx = w.p, w.capex
    out = []
    def T(name: str, cols: str, pk: str) -> Table:
        t = Table(name, [tuple(c.split(":")) for c in cols.split()], pk.split())  # type: ignore[misc]
        out.append(t)
        return t
    pj = T("projects", "project_no:TEXT title:TEXT company_code:TEXT asset_code:TEXT project_type:TEXT changed_at:TEXT", "project_no")
    af = T("afes", "afe_no:TEXT project_no:TEXT afe_type:TEXT expensed:INTEGER currency:TEXT baseline_amount:REAL approved_on:TEXT "
                   "approver_persona:TEXT status:TEXT start_period:TEXT end_period:TEXT jv_ref:TEXT title:TEXT changed_at:TEXT", "afe_no")
    wb = T("wbs_elements", "wbs:TEXT afe_no:TEXT phase:TEXT description:TEXT changed_at:TEXT", "wbs")
    for a in cx.afes:
        if a["approved_on"] > p.as_of - timedelta(days=1):
            continue
        ts = iso(a["approved_on"], 11)
        asset = nat.field_tag.get(a["asset"]) if a["asset"] else None
        pj.final.append({"project_no": a["project"], "title": a["title"], "company_code": nat.ent[a["entity"]]["capex"], "asset_code": asset,
                         "project_type": a["type"], "changed_at": ts})
        appr = "PER-BU-HEAD" if a["baseline_usd"] <= 2e6 else ("PER-CFO" if a["baseline_usd"] <= 25e6 else "BOARD")
        af.final.append({"afe_no": a["native"], "project_no": a["project"], "afe_type": a["type"], "expensed": int(a["expensed"]),
                         "currency": "USD", "baseline_amount": a["baseline_usd"], "approved_on": a["approved_on"].isoformat(),
                         "approver_persona": appr, "status": a["status"], "start_period": period(a["start"]), "end_period": period(a["end"]),
                         "jv_ref": JV_NATIVE.get(a["jv"]) if a["jv"] else None, "title": a["title"], "changed_at": ts})
        wb.final.append({"wbs": a["wbs"], "afe_no": a["native"], "phase": "EXECUTE", "description": a["title"][:60], "changed_at": ts})
    known = {a["id"] for a in cx.afes if a["approved_on"] <= p.as_of - timedelta(days=1)}
    ch = T("afe_changes", "change_no:TEXT afe_no:TEXT amount:REAL status:TEXT requested_on:TEXT decided_on:TEXT approver_persona:TEXT "
                          "reason:TEXT changed_at:TEXT", "change_no")
    late = sorted([c for c in cx.changes if c["status"] == "approved" and c["decided_on"] and c["decided_on"] <= date(2026, 10, 31)],
                  key=lambda c: (c["decided_on"], c["change_id"]))
    late_id = late[-1]["change_id"] if late else None
    for c in cx.changes:
        if c["afe"] not in known:
            continue
        ts = iso(c["decided_on"] or c["requested_on"], 12)
        if c["change_id"] == late_id:
            ts = f"{(p.as_of - timedelta(days=1)).isoformat()}T16:00:00Z"  # entered late (incremental), back-dated decision
            extras["capex_revision"] = {"change_no": c["change_id"], "decided_on": c["decided_on"].isoformat(), "entered": ts}
        ch.final.append({"change_no": c["change_id"], "afe_no": nat.afe[c["afe"]], "amount": amt(c["amount_c"]), "status": c["status"],
                         "requested_on": c["requested_on"].isoformat(), "decided_on": c["decided_on"].isoformat() if c["decided_on"] else None,
                         "approver_persona": c["approver_persona"], "reason": c["reason"], "changed_at": ts})
    ph = T("phasing", "afe_no:TEXT period:TEXT baseline_amount:REAL current_amount:REAL changed_at:TEXT", "afe_no period")
    for r in cx.phasing:
        if r["afe"] in known:
            a = cx.by_id[r["afe"]]
            ph.final.append({"afe_no": nat.afe[r["afe"]], "period": r["period"], "baseline_amount": amt(r["baseline_c"]),
                             "current_amount": amt(r["current_c"]), "changed_at": iso(a["approved_on"], 11)})
    fs = T("forecast_spend", "afe_no:TEXT period:TEXT amount:REAL changed_at:TEXT", "afe_no period")
    for s in cx.spend:
        if s["afe"] in known and s["kind"] == "forecast":
            fs.final.append({"afe_no": nat.afe[s["afe"]], "period": s["period"], "amount": amt(s["amount_c"]), "changed_at": "2026-10-31T18:00:00Z"})
    ca = T("cost_actuals", "afe_no:TEXT wbs:TEXT period:TEXT amount_usd:REAL source_ref:TEXT changed_at:TEXT", "afe_no wbs period")
    wbs2afe = {a["wbs_master"]: a for a in cx.afes}
    def ca_derive(stage: str) -> list[dict[str, Any]]:
        h = hwm(p, "base") if stage == "base" else hwm(p, "incremental")
        agg: dict[tuple[str, str], list[Any]] = {}
        for x in w.led.lines:
            if not x["wbs"] or x["wbs"] not in wbs2afe or iso(x["cpudt"]) > h:
                continue
            per = "OPENING" if x["budat"] == p.history_start and x["acct"] == "150200" and x["belnr"] and \
                _is_opening(w, x) else f"{x['year']:04d}-{x['month']:02d}"
            k = (x["wbs"], per)
            a_ = agg.setdefault(k, [0, ""])
            a_[0] += x["usd"]
            a_[1] = max(a_[1], iso(x["cpudt"]))
        rows = []
        for (wbs, per), (usd, ts) in sorted(agg.items()):
            a = wbs2afe[wbs]
            rows.append({"afe_no": a["native"], "wbs": a["wbs"], "period": per, "amount_usd": amt(usd), "source_ref": "ERP cost collection by WBS",
                         "changed_at": ts})
        return rows
    ca.derive = ca_derive
    cm = T("commitments", "afe_no:TEXT as_of:TEXT open_commitment_usd:REAL changed_at:TEXT", "afe_no as_of")
    oc = w.proc.open_commitments()
    def cm_derive(stage: str) -> list[dict[str, Any]]:
        rows = []
        for st in ("base",) if stage == "base" else ("base", "incremental"):
            asof = (p.as_of - timedelta(days=1)) if st == "base" else p.as_of
            agg: dict[str, int] = defaultdict(int)
            for r in oc:
                if r["afe"]:
                    agg[r["afe"]] += r["open_c"] if r["ccy"] == "USD" else round(r["open_c"] * 1.12)
            for afe, v in sorted(agg.items()):
                if v and afe in known:
                    rows.append({"afe_no": nat.afe[afe], "as_of": asof.isoformat(), "open_commitment_usd": amt(v),
                                 "changed_at": f"{asof.isoformat()}T05:00:00Z"})
        return rows
    cm.derive = cm_derive
    ev = T("eac_versions", "afe_no:TEXT version:INTEGER version_date:TEXT actual_to_date:REAL eac:REAL etc:REAL basis:TEXT changed_at:TEXT",
           "afe_no version")
    for e in cx.eac:
        if e["afe"] in known:
            ev.final.append({"afe_no": nat.afe[e["afe"]], "version": e["version"], "version_date": e["version_date"].isoformat(),
                             "actual_to_date": amt(e["actual_to_date_c"]), "eac": amt(e["eac_c"]), "etc": amt(e["etc_c"]), "basis": e["basis"],
                             "changed_at": iso(e["version_date"] + timedelta(days=8), 9)})
    # Incremental: a fresh EAC version for the JV compression AFE (overrun risk grows).
    cmp_ = cx.by_key("FX-QJV-CMP")
    last = [e for e in cx.eac if e["afe"] == cmp_["id"]]
    if last:
        e = last[-1]
        ev.final.append({"afe_no": cmp_["native"], "version": e["version"] + 1, "version_date": (p.as_of - timedelta(days=1)).isoformat(),
                         "actual_to_date": amt(e["actual_to_date_c"]), "eac": amt(int(e["eac_c"] * 1.02)),
                         "etc": amt(int(e["eac_c"] * 1.02) - e["actual_to_date_c"]), "basis": "operator cost report revision (synthetic)",
                         "changed_at": f"{(p.as_of - timedelta(days=1)).isoformat()}T17:30:00Z"})
    ms = T("milestones", "afe_no:TEXT seq:INTEGER milestone:TEXT planned_date:TEXT actual_date:TEXT changed_at:TEXT", "afe_no seq")
    for r in cx.milestones:
        if r["afe"] in known:
            ms.final.append({"afe_no": nat.afe[r["afe"]], "seq": r["seq"], "milestone": r["milestone"], "planned_date": r["planned_date"].isoformat(),
                             "actual_date": r["actual_date"].isoformat() if r["actual_date"] else None, "changed_at": iso(cx.by_id[r["afe"]]["approved_on"], 11)})
    from ..world.capex import CARRYOVER_RULES  # noqa: PLC0415
    cr = T("carryover_rules", "rule_id:TEXT rule_text:TEXT changed_at:TEXT", "rule_id")
    for r in CARRYOVER_RULES:
        cr.final.append({"rule_id": r["rule_id"], "rule_text": r["text"], "changed_at": "2026-09-01T08:00:00Z"})
    commit_by_afe: dict[str, int] = defaultdict(int)
    for r in oc:
        if r["afe"]:
            commit_by_afe[r["afe"]] += r["open_c"] if r["ccy"] == "USD" else round(r["open_c"] * 1.12)
    cands, allocs = cx.carryover(commit_by_afe)
    cc_ = T("carryover_candidates", "candidate_id:TEXT afe_no:TEXT phasing_2026:REAL actual_2026:REAL forecast_nov_dec:REAL underspend:REAL "
                                    "open_commitment:REAL progress:REAL rules_passed:TEXT eligible:INTEGER changed_at:TEXT", "candidate_id")
    for c in cands:
        if c["afe"] in known:
            cc_.final.append({"candidate_id": c["candidate_id"], "afe_no": nat.afe[c["afe"]], "phasing_2026": amt(c["phasing_2026_c"]),
                              "actual_2026": amt(c["actual_2026_c"]), "forecast_nov_dec": amt(c["forecast_nov_dec_c"]),
                              "underspend": amt(c["underspend_c"]), "open_commitment": amt(c["open_commitment_c"]), "progress": c["progress"],
                              "rules_passed": ",".join(k for k, v in c["rules"].items() if v), "eligible": int(c["eligible"]),
                              "changed_at": "2026-11-02T09:00:00Z"})
    al = T("carryover_allocations", "allocation_id:TEXT candidate_id:TEXT afe_no:TEXT approved_amount:REAL status:TEXT approved_on:TEXT "
                                    "approver_persona:TEXT budget_version:TEXT changed_at:TEXT", "allocation_id")
    for a in allocs:
        if a["afe"] in known:
            al.final.append({"allocation_id": a["allocation_id"], "candidate_id": a["candidate_id"], "afe_no": nat.afe[a["afe"]],
                             "approved_amount": amt(a["approved_c"]), "status": a["status"], "approved_on": a["approved_on"].isoformat(),
                             "approver_persona": a["approver_persona"], "budget_version": a["budget_version"], "changed_at": "2026-11-10T16:00:00Z"})
    return out


def _is_opening(w: World, x: dict[str, Any]) -> bool:
    return x["belnr"] in w._ob_belnr  # type: ignore[attr-defined]


# ============================================================================== SRC-COMM
def comm_tables(w: World, nat: Native, extras: dict[str, Any]) -> list[Table]:
    p, ops = w.p, w.ops
    out = []
    def T(name: str, cols: str, pk: str) -> Table:
        t = Table(name, [tuple(c.split(":")) for c in cols.split()], pk.split())  # type: ignore[misc]
        out.append(t)
        return t
    cp = T("counterparties", "cp_code:TEXT name:TEXT kind:TEXT country:TEXT changed_at:TEXT", "cp_code")
    for c in w.m["customer"]:
        cp.final.append({"cp_code": c["comm"], "name": c["name"], "kind": c["kind"], "country": c["country"], "changed_at": "2023-01-03T08:00:00Z"})
    for s in w.m["supplier"]:
        if s["category"] == "CRUDE":
            cp.final.append({"cp_code": f"V-{s['proc'][2:]}", "name": s["name"], "kind": "crude_seller", "country": s["country"],
                             "changed_at": "2023-01-03T08:00:00Z"})
    seller_cp = {s["id"]: f"V-{s['proc'][2:]}" for s in w.m["supplier"] if s["category"] == "CRUDE"}
    extras["comm_crude_sellers"] = seller_cp
    ct = T("contracts", "contract_no:TEXT kind:TEXT cp_code:TEXT seller_code:TEXT product_code:TEXT pricing_basis:TEXT premium:REAL currency:TEXT "
                        "start_date:TEXT end_date:TEXT changed_at:TEXT", "contract_no")
    seen = set()
    for s in ops.sales + ops.mid_sales + ops.product_sales:
        if s["contract"] in seen:
            continue
        seen.add(s["contract"])
        kind = s.get("kind") or ("crude_sale" if s["product"] == "PRD-CRUDE" else ("gas_sale" if s["product"] == "PRD-GAS" else "product_sale"))
        basis = {"PRD-CRUDE": "Brent 5-day window + OSP + premium", "PRD-GAS": "fixed contract price per MMBTU"}.get(s["product"], "monthly average quote")
        ct.final.append({"contract_no": s["contract"], "kind": kind, "cp_code": nat.cus_comm[s["customer"]],
                         "seller_code": nat.comm_seller[s["entity"]], "product_code": PRODUCT_NATIVE[s["product"]][1], "pricing_basis": basis,
                         "premium": s.get("premium", 0.0), "currency": "USD", "start_date": "2023-01-01", "end_date": "2027-12-31",
                         "changed_at": "2023-01-03T08:00:00Z"})
    for sid, code in seller_cp.items():
        ct.final.append({"contract_no": f"CTR-B-{code}", "kind": "crude_purchase", "cp_code": code, "seller_code": nat.comm_seller["NEG-015"],
                         "product_code": "CRD", "pricing_basis": "Brent 5-day window - 0.90", "premium": -0.9, "currency": "USD",
                         "start_date": "2023-01-01", "end_date": "2027-12-31", "changed_at": "2023-01-03T08:00:00Z"})
    lf = T("liftings", "lifting_no:TEXT terminal_code:TEXT product_code:TEXT bl_date:TEXT bl_qty:INTEGER outturn_qty:INTEGER unit:TEXT "
                       "cp_code:TEXT contract_no:TEXT changed_at:TEXT", "lifting_no")
    sale_by_lift = {s["lifting_id"]: s for s in ops.sales if s["lifting_id"]}
    for x in ops.liftings:
        if x["bl_date"] < p.history_start:
            continue
        s = sale_by_lift[x["lifting_id"]]
        lf.final.append({"lifting_no": x["lifting_id"], "terminal_code": f"TERM-{nat.field_tag[x['field']]}", "product_code": "CRD",
                         "bl_date": x["bl_date"].isoformat(), "bl_qty": x["qty_bbl"], "outturn_qty": int(round(x["qty_bbl"] * 0.9985)),
                         "unit": "BBL", "cp_code": nat.cus_comm[s["customer"]], "contract_no": s["contract"], "changed_at": iso(x["bl_date"], 20)})
    # Revision (incremental): a November lifting's outturn quantity confirmed after discharge.
    nov = [r for r in lf.final if r["bl_date"] >= f"{p.as_of.year}-{p.as_of.month:02d}-01" and r["changed_at"] <= hwm(p, "base")]
    if nov:
        r = nov[0]
        lf.base_override[lf.key(r)] = dict(r)
        r["outturn_qty"] = r["bl_qty"] - 412
        r["changed_at"] = f"{(p.as_of - timedelta(days=1)).isoformat()}T11:40:00Z"
        extras["comm_revision"] = {"lifting_no": r["lifting_no"], "outturn_qty": r["outturn_qty"]}
    si = T("sales_invoices", "invoice_no:TEXT kind:TEXT lifting_no:TEXT contract_no:TEXT cp_code:TEXT seller_code:TEXT terminal_code:TEXT "
                             "product_code:TEXT invoice_date:TEXT qty:INTEGER unit:TEXT benchmark_price:REAL osp_diff:REAL premium:REAL "
                             "unit_price:REAL currency:TEXT amount:REAL changed_at:TEXT", "invoice_no")
    for s in ops.sales + ops.mid_sales + ops.product_sales:
        if s["date"] < p.history_start:
            continue
        kind = s.get("kind") or ("crude" if s["product"] == "PRD-CRUDE" else ("gas" if s["product"] == "PRD-GAS" else "product"))
        si.final.append({"invoice_no": s["invoice_id"], "kind": kind, "lifting_no": s.get("lifting_id"), "contract_no": s["contract"],
                         "cp_code": nat.cus_comm[s["customer"]], "seller_code": nat.comm_seller[s["entity"]],
                         "terminal_code": f"TERM-{nat.field_tag[s['field']]}" if s.get("field") else None,
                         "product_code": PRODUCT_NATIVE[s["product"]][1], "invoice_date": s["date"].isoformat(), "qty": s["qty"],
                         "unit": s["unit"], "benchmark_price": s.get("benchmark"), "osp_diff": s.get("osp_diff"), "premium": s.get("premium"),
                         "unit_price": s["unit_price"], "currency": s["ccy"], "amount": amt(s["amount_c"]), "changed_at": iso(s["date"], 21)})
    rc = T("crude_receipts", "receipt_no:TEXT receipt_date:TEXT qty:INTEGER unit:TEXT source:TEXT cp_code:TEXT bl_date:TEXT unit_price:REAL "
                             "amount:REAL invoice_ref:TEXT changed_at:TEXT", "receipt_no")
    for r in ops.crude_receipts:
        if r["date"] < p.history_start:
            continue
        rc.final.append({"receipt_no": r["receipt_id"], "receipt_date": r["date"].isoformat(), "qty": r["qty_bbl"], "unit": "BBL",
                         "source": r["source"], "cp_code": seller_cp.get(r["seller"], nat.comm_seller.get(r["seller"])),
                         "bl_date": r["bl_date"].isoformat(), "unit_price": r["price"], "amount": amt(r["amount_c"]),
                         "invoice_ref": r["invoice_ref"], "changed_at": iso(r["date"], 19)})
    st = T("stock_daily", "location:TEXT product_code:TEXT stock_date:TEXT opening:INTEGER production_in:INTEGER receipts:INTEGER "
                          "liftings:INTEGER losses:INTEGER closing:INTEGER unit:TEXT changed_at:TEXT", "location product_code stock_date")
    for r in ops.stock + ops.product_stock:
        if r["date"] < p.history_start:
            continue
        st.final.append({"location": r["location"], "product_code": PRODUCT_NATIVE[r["product"]][1], "stock_date": r["date"].isoformat(),
                         "opening": r["opening"], "production_in": r["production_in"], "receipts": r["receipts"], "liftings": r["liftings"],
                         "losses": r["losses"], "closing": r["closing"], "unit": "BBL", "changed_at": iso(r["date"] + timedelta(days=1), 4)})
    for r in ops.refinery_daily:  # crude tank at the refinery as a stock location
        st.final.append({"location": "TANK-NL1-CRUDE", "product_code": "CRD", "stock_date": r["date"].isoformat(), "opening": r["tank_opening"],
                         "production_in": 0, "receipts": r["tank_receipts"], "liftings": r["crude_intake_bbl"], "losses": r["tank_losses"],
                         "closing": r["tank_closing"], "unit": "BBL", "changed_at": iso(r["date"] + timedelta(days=1), 4)})
    rd = T("refinery_daily", "run_date:TEXT unit_code:TEXT crude_intake:INTEGER utilisation:REAL availability:REAL fuel_and_loss:INTEGER "
                             "changed_at:TEXT", "run_date unit_code")
    for r in ops.refinery_daily:
        rd.final.append({"run_date": r["date"].isoformat(), "unit_code": "NL1", "crude_intake": r["crude_intake_bbl"], "utilisation": r["utilisation"],
                         "availability": r["availability"], "fuel_and_loss": r["fuel_and_loss_bbl"], "changed_at": iso(r["date"] + timedelta(days=1), 4)})
    ry = T("refinery_yields", "run_date:TEXT unit_code:TEXT product_code:TEXT output:INTEGER yield_pct:REAL changed_at:TEXT", "run_date unit_code product_code")
    for r in ops.yields:
        ry.final.append({"run_date": r["date"].isoformat(), "unit_code": "NL1", "product_code": PRODUCT_NATIVE[r["product"]][1], "output": r["output_bbl"],
                         "yield_pct": r["yield_pct"], "changed_at": iso(r["date"] + timedelta(days=1), 4)})
    ta = T("turnarounds", "ta_id:TEXT unit_code:TEXT start_date:TEXT end_date:TEXT availability:REAL scope:TEXT kind:TEXT changed_at:TEXT", "ta_id")
    for t in settings.company()["refinery"]["turnarounds"]:
        ta.final.append({"ta_id": t["id"], "unit_code": "NL1", "start_date": t["start"], "end_date": t["end"], "availability": t["availability"],
                         "scope": t["scope"], "kind": t["kind"], "changed_at": "2024-11-15T09:00:00Z"})
    return out


# ============================================================================== file sources
def hr_files(w: World, nat: Native, root: Path, stage: str, extras: dict[str, Any]) -> list[Path]:
    p, people = w.p, w.people
    written = []
    for mo in months(p.history_start, p.as_of):
        delivered = month_end(mo) + timedelta(days=3)
        if delivered > p.as_of:
            continue
        versions = [(1, f"{delivered.isoformat()}T09:00:00Z")]
        if period(mo) == "2026-09":
            versions.append((2, f"{(p.as_of - timedelta(days=1)).isoformat()}T10:00:00Z"))
        for ver, ts in versions:
            st = "base" if ts <= hwm(p, "base") else "incremental"
            if st != stage:
                continue
            d = root / period(mo) / f"v{ver}"
            per = period(mo)
            pos_rows, hc = [], defaultdict(lambda: [0, 0.0, 0])
            for pos in people.positions:
                if mo < pos["created"]:
                    continue
                filled = people.filled.get((pos["id"], per), False)
                pos_rows.append({"position_no": pos["hr"], "org_unit": nat.ent[pos["entity"]]["hr"], "cost_centre": pos["cc_hr"],
                                 "grade": pos["grade"], "job_family": pos["family"], "fte": pos["fte"], "status": "FILLED" if filled else "VACANT",
                                 "persona_role": pos["persona"], "created_on": pos["created"], "snapshot_date": month_end(mo)})
                h = hc[pos["cc_hr"]]
                if filled:
                    h[0] += 1
                    h[1] += pos["fte"]
                else:
                    h[2] += 1
            write_parquet(d / "positions.parquet", pos_rows)
            write_csv(d / "headcount.csv", [{"snapshot_date": month_end(mo).isoformat(), "cost_centre": k, "headcount": v[0],
                                             "fte": round(v[1], 2), "vacancies": v[2]} for k, v in sorted(hc.items())])
            write_csv(d / "movements.csv", [{"period": per, "cost_centre": nat.cc_hr[cc], "hires": v[0], "leavers": v[1]}
                                            for (cc, pp), v in sorted(people.moves.items()) if pp == per],
                      ["period", "cost_centre", "hires", "leavers"])
            pay = []
            for r in sorted(w.payroll.get(per, {}).values(), key=lambda x: x["cc"]):
                base = r["base_c"]
                if per == "2026-09" and ver == 1 and r["cc"] == "CC-NEG-006-FIN":
                    base = int(round(base * 0.97))  # error corrected by the v2 drop
                pay.append({"period": per, "org_unit": nat.ent[r["entity"]]["hr"], "cost_centre": nat.cc_hr[r["cc"]], "currency": r["ccy"],
                            "base_pay": amt(base), "allowances": amt(r["allow_c"]), "total_cost": amt(base + r["allow_c"]),
                            "headcount": r["hc"], "fte": r["fte"]})
            write_csv(d / "payroll_actual.csv", pay)
            plan_years = [mo.year] + ([mo.year + 1] if mo.month >= 10 else [])
            plan = []
            for y in plan_years:
                for pm in months(date(y, 1, 1), date(y, 12, 1)):
                    for r in sorted(w.people.payroll_plan(y, pm).values(), key=lambda x: x["cc"]):
                        plan.append({"plan_version": f"HR-PLAN-{y}" + ("" if y <= 2026 else "-DRAFT"), "plan_year": y, "period": period(pm),
                                     "cost_centre": nat.cc_hr[r["cc"]], "currency": r["ccy"], "base_pay": amt(r["base_c"]),
                                     "allowances": amt(r["allow_c"]), "total_cost": amt(r["base_c"] + r["allow_c"]), "fte": r["fte"]})
            write_csv(d / "payroll_plan.csv", plan)
            files = sorted(x for x in d.iterdir() if x.name != "manifest.json")
            write_json(d / "manifest.json", {"drop_id": f"HRDROP-{per}-v{ver}", "period": per, "version": ver, "delivered_at": ts,
                                             "files": {f.name: sha256_file(f) for f in files}, "label": "SYNTHETIC DEMO"})
            written.append(d)
    return written


def _people_plan_cache(w: World) -> None:
    cache: dict[tuple[int, date], Any] = {}
    orig = w.people.payroll_plan
    def cached(y: int, mo: date) -> Any:
        if (y, mo) not in cache:
            cache[(y, mo)] = orig(y, mo)
        return cache[(y, mo)]
    w.people.payroll_plan = cached  # type: ignore[method-assign]


def prod_files(w: World, nat: Native, root: Path, stage: str, extras: dict[str, Any]) -> list[Path]:
    p, ops = w.p, w.ops
    written: list[Path] = []
    last = p.as_of - timedelta(days=1)
    def split(rows: list[dict[str, Any]], key: str) -> dict[tuple[str, str], list[dict[str, Any]]]:
        out: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for r in rows:
            d = r[key]
            part = "part-0002-incr" if d == last else "part-0001"
            out[(f"{d.year:04d}-{d.month:02d}", part)].append(r)
        return out
    def emit(table: str, rows: list[dict[str, Any]], key: str) -> None:
        for (per, part), rs in sorted(split(rows, key).items()):
            st = "incremental" if part.endswith("incr") else "base"
            if st == stage:
                f = root / table / per / f"{part}.parquet"
                write_parquet(f, rs)
                written.append(f)
    op = [r for r in ops.field_daily if ops.fields[r["field"]]["operated"]]
    nop = [r for r in ops.field_daily if not ops.fields[r["field"]]["operated"]]
    def frow(r: dict[str, Any], extra: dict[str, Any] | None = None) -> dict[str, Any]:
        d = {"field_tag": nat.field_tag[r["field"]], "prod_date": r["date"], "gross_oil_bbl": r["gross_oil_bbl"],
             "gross_gas_mscf": r["gross_gas_mscf"], "water_bbl": r["water_bbl"], "availability": r["availability"], "record_version": 1,
             "recorded_at": iso(r["date"] + timedelta(days=1), 5, 30)}
        d.update(extra or {})
        return d
    emit("field_daily", [frow(r) for r in op], "prod_date")
    emit("nonop_daily", [frow(r, {"operator": ops.fields[r["field"]]["operator"]}) for r in nop], "prod_date")
    emit("well_daily", [{"well_tag": nat.well_tag[r["well"]], "prod_date": r["date"], "hours_on": r["hours_on"], "oil_bbl": r["oil_bbl"],
                         "gas_mscf": r["gas_mscf"], "water_bbl": r["water_bbl"], "record_version": 1,
                         "recorded_at": iso(r["date"] + timedelta(days=1), 5, 30)} for r in ops.well_daily], "prod_date")
    meters = [{"meter_tag": nat_m(w, r["meter"]), "well_tag": nat.well_tag[r["well"]], "reading_date": r["date"], "cum_oil_bbl": r["cum_oil_bbl"],
               "cum_gas_mscf": r["cum_gas_mscf"], "record_version": 1, "recorded_at": iso(r["date"] + timedelta(days=1), 5, 30)} for r in ops.meter]
    # Revision: one meter's readings were frozen (telemetry glitch) on three November days; corrected as record_version 2.
    first = w.m["well"][0]["meter"]
    bad_days = [last - timedelta(days=k) for k in (7, 6, 5)]
    frozen = {}
    for r in meters:
        if r["meter_tag"] == first and r["reading_date"] == bad_days[0] - timedelta(days=1):
            frozen = r
    revised = []
    for r in meters:
        if r["meter_tag"] == first and r["reading_date"] in bad_days and frozen:
            revised.append(dict(r, record_version=2, recorded_at=f"{last.isoformat()}T13:10:00Z"))
            r["cum_oil_bbl"], r["cum_gas_mscf"] = frozen["cum_oil_bbl"], frozen["cum_gas_mscf"]
    emit("meter_readings", meters, "reading_date")
    if stage == "incremental" and revised:
        f = root / "meter_readings" / period(last) / "part-0003-rev.parquet"
        write_parquet(f, revised)
        written.append(f)
        extras["prod_revision"] = {"meter": first, "days": [d.isoformat() for d in bad_days]}
    emit("well_downtime", [{"well_tag": nat.well_tag[r["well"]], "down_date": r["date"], "hours_down": r["hours_down"], "reason": r["reason"],
                            "planned": r["planned"], "incident_ref": r["incident"]} for r in ops.well_downtime], "down_date")
    emit("facility_daily", [{"facility_tag": r["facility"].replace("FAC-", ""), "op_date": r["date"], "throughput": r["throughput"],
                             "unit": r["unit"], "availability": r["availability"], "ngl_bbl": r["ngl_bbl"], "residue_mmbtu": r["residue_mmbtu"]}
                            for r in ops.facility_daily], "op_date")
    if stage == "base":
        ev = [{"event_no": e["event_id"], "field_tag": nat.field_tag[e["field"]], "start_date": e["start"], "end_date": e["end"], "kind": e["kind"],
               "cause": e["cause"], "availability": e["availability"], "deferred_gross_oil_bbl": e["deferred_gross_oil_bbl"],
               "incident_ref": e["incident"]} for e in ops.events]
        f = root / "downtime_events" / "events.parquet"
        write_parquet(f, ev)
        written.append(f)
        noms = [{"facility_tag": n["facility"].replace("FAC-", ""), "period": n["period"], "shipper_code": nat.cus_comm[n["shipper"]],
                 "nominated_bbl": n["nominated_bbl"], "actual_bbl": n["actual_bbl"]} for n in ops.nominations]
        f = root / "nominations" / "nominations.parquet"
        write_parquet(f, noms)
        written.append(f)
        for y in sorted({mo.year for mo in months(p.history_start, p.as_of)} | {2027}):
        # production plan per budget version (daily, gross)
            ver = f"PLAN-BUD-{y}" + ("-WRK" if y == 2027 else "")
            rows = []
            for fid in ops.fields:
                for d in (date(y, 1, 1) + timedelta(days=i) for i in range((date(y, 12, 31) - date(y, 1, 1)).days + 1)):
                    r = ops.plan_day(fid, d)
                    rows.append({"plan_version": ver, "field_tag": nat.field_tag[fid], "plan_date": d, "plan_oil_bbl": r["plan_oil_bbl"],
                                 "plan_gas_mscf": r["plan_gas_mscf"], "planned_availability": round(ops.avail_plan(fid, d), 4)})
            f = root / "production_plan" / f"{ver}.parquet"
            write_parquet(f, rows)
            written.append(f)
    return written


def nat_m(w: World, meter: str) -> str:
    return meter


def jv_files(w: World, nat: Native, root: Path, stage: str, extras: dict[str, Any]) -> list[Path]:
    p, jv = w.p, w.jv
    written = []
    jvm = {j["id"]: j for j in w.m["jv"]}
    periods = sorted({(x["jv"], x["period"]) for x in jv.jib})
    for jid, per in periods:
        j = jvm[jid]
        delivered = next(x["billing_date"] for x in jv.jib if x["jv"] == jid and x["period"] == per)
        versions = [(1, f"{delivered.isoformat()}T09:00:00Z")]
        if per == "2026-10":
            versions.append((2, f"{(p.as_of - timedelta(days=1)).isoformat()}T14:00:00Z"))
        for ver, ts in versions:
            st = "base" if ts <= hwm(p, "base") else "incremental"
            if st != stage:
                continue
            d = root / j["operator"] / per / f"v{ver}"
            jvn = JV_NATIVE[jid]
            write_csv(d / "jv_master.csv", [{"jv_code": jvn, "jv_name": j["name"], "operator": j["operator_name"], "field_code": jvn,
                                             "billing_currency": "USD"}])
            wi_rows = [{"jv_code": jvn, "partner_code": JV_PARTNER_NATIVE[j["neg_entity"]], "wi": x["wi"], "period": x["period"]}
                       for x in jv.wi_published if x["jv"] == jid and x["period"] == per]
            for pt in w.m["jv_partner_interest"]:
                if pt["jv"] == jid and pt["from"] <= f"{per}-28" and (pt["to"] is None or f"{per}-01" <= pt["to"]):
                    wi_rows.append({"jv_code": jvn, "partner_code": JV_PARTNER_NATIVE[pt["partner"]], "wi": pt["share"], "period": per})
            write_csv(d / "wi_schedule.csv", wi_rows)
            jib = [{"jv_code": jvn, "period": x["period"], "line": x["line"], "cost_code": x["cost_code"], "description": x["description"],
                    "gross_usd": amt(x["gross_c"]), "partner_code": JV_PARTNER_NATIVE[x["partner"]], "wi_applied": x["wi_applied"],
                    "partner_share_usd": amt(x["share_c"]), "afe_ref": x["afe_ref"], "capital": "Y" if x["capital"] else "N"}
                   for x in jv.jib if x["jv"] == jid and x["period"] == per]
            write_xlsx(d / "jib.xlsx", "JIB", jib)
            write_csv(d / "cash_calls.csv", [{"cash_call_no": c["cash_call_id"], "jv_code": jvn, "period": c["period"],
                                              "partner_code": JV_PARTNER_NATIVE[c["partner"]], "called_usd": amt(c["called_c"]),
                                              "due_date": c["due_date"].isoformat()} for c in jv.cash_calls if c["jv"] == jid and c["period"] == per])
            write_csv(d / "partner_invoice.csv", [{"invoice_no": i["invoice_no"], "jv_code": jvn, "period": i["period"],
                                                   "partner_code": JV_PARTNER_NATIVE[i["partner"]], "billed_usd": amt(i["billed_c"]),
                                                   "cash_call_applied_usd": amt(i["cash_call_applied_c"]), "net_due_usd": amt(i["net_due_c"]),
                                                   "invoice_date": i["invoice_date"].isoformat()}
                                                  for i in jv.partner_invoices if i["jv"] == jid and i["period"] == per])
            write_csv(d / "production_allocation.csv", [{"jv_code": jvn, "period": a["period"], "gross_oil_bbl": a["gross_oil_bbl"],
                                                         "gross_gas_mscf": a["gross_gas_mscf"], "partner_code": JV_PARTNER_NATIVE[a["partner"]],
                                                         "wi": a["wi"], "entitlement_oil_bbl": a["entitlement_oil_bbl"],
                                                         "entitlement_gas_mscf": a["entitlement_gas_mscf"]}
                                                        for a in jv.allocation if a["jv"] == jid and a["period"] == per])
            # The operator's query log (as the operator records it) — NEG's own dispute view is in the canonical layer.
            write_csv(d / "disputes.csv", [{"query_no": x["dispute_id"], "jv_code": jvn, "raised_on": x["raised_on"].isoformat(),
                                            "periods": x["periods"], "kind": x["kind"], "amount_usd": amt(x["amount_c"]), "status": x["status"],
                                            "description": x["description"]} for x in jv.disputes
                                           if x["jv"] == jid and x["raised_on"] <= delivered],
                      ["query_no", "jv_code", "raised_on", "periods", "kind", "amount_usd", "status", "description"])
            if per.endswith("-01") or per == "2026-10" or per == period(p.history_start):
                years = [int(per[:4])] if per != "2026-10" else [2027]
                bud = [{"jv_code": jvn, "budget_year": b["budget_year"], "budget_version": ver if per == "2026-10" else 1,
                        "period": b["period"], "cost_code": b["cost_code"],
                        "gross_usd": amt(int(b["gross_c"] * (1.02 if (per == "2026-10" and ver == 2) else 1.0))), "status": b["status"]}
                       for b in jv.budget if b["jv"] == jid and b["budget_year"] in years]
                write_xlsx(d / "operator_budget.xlsx", "BUDGET", bud)
            files = sorted(x for x in d.iterdir() if x.name != "manifest.json")
            write_json(d / "manifest.json", {"package_id": f"{j['operator']}-{per}-v{ver}", "jv_code": jvn, "period": per, "version": ver,
                                             "delivered_at": ts, "files": {f.name: sha256_file(f) for f in files}, "label": "SYNTHETIC DEMO"})
            written.append(d)
    return written


def mkt_files(w: World, nat: Native, root: Path, stage: str, extras: dict[str, Any]) -> list[Path]:
    p, mk = w.p, w.mk
    written = []
    last = p.as_of - timedelta(days=1)
    start = months(p.history_start, p.as_of)[0]
    for mo in [date(start.year, start.month, 1) - timedelta(days=1)] + months(start, p.as_of):
        mo = mo.replace(day=1)
        per = period(mo)
        if month_end(mo) < last:
            vers = [(1, month_end(mo), f"{(month_end(mo) + timedelta(days=1)).isoformat()}T05:00:00Z")]
            if per == "2026-10":
                vers.append((2, month_end(mo), f"{last.isoformat()}T12:00:00Z"))
        else:
            vers = [(1, last - timedelta(days=1), f"{last.isoformat()}T05:00:00Z"), (2, last, f"{p.as_of.isoformat()}T05:00:00Z")]
        for ver, upto, ts in vers:
            st = "base" if ts <= hwm(p, "base") else "incremental"
            if st != stage:
                continue
            snap = {"snapshot_id": f"MKT-{per}-v{ver}", "period": per, "version": ver, "published_at": ts, "label": "SYNTHETIC DEMO",
                    "series": [], "fx": [], "osp_adjustments": [], "cpi": [], "curve": []}
            dd = [d for d in mk.trading_days if d.year == mo.year and d.month == mo.month and d <= upto]
            snap["series"].append({"series_code": SERIES["BRENT"], "unit": "USD/BBL", "points": [[d.isoformat(), mk.brent[d]] for d in dd]})
            snap["series"].append({"series_code": SERIES["GAS_INDEX"], "unit": "USD/MMBTU", "points": [[d.isoformat(), mk.gas_index[d]] for d in dd]})
            for prd, (_, comm, _) in PRODUCT_NATIVE.items():
                if (prd, dd[0] if dd else None) in mk.product:
                    snap["series"].append({"series_code": f"PQ_{comm}", "unit": "USD/BBL", "points": [[d.isoformat(), mk.product[(prd, d)]] for d in dd]})
            for c in ("EUR", "GBP", "AED", "OMR", "QAR"):
                snap["fx"].append({"series_code": SERIES[f"FX_{c}USD"], "base_ccy": c, "quote_ccy": "USD", "rate_type": "M",
                                   "points": [[d.isoformat(), mk.fx[(c, d)]] for d in dd]})
            if month_end(mo) <= upto:
                for (g, pp), v in sorted(mk.osp.items()):
                    if pp == per:
                        snap["osp_adjustments"].append({"grade": g, "period": pp, "osp_diff_usd_bbl": v})
                for (cty, pp), v in sorted(mk.cpi.items()):
                    if pp == per:
                        snap["cpi"].append({"country": cty, "period": pp, "index": round(v + (0.1 if (per == "2026-10" and ver == 2) else 0), 2)})
                for (pp, t), v in sorted(mk.curves.items()):
                    if pp == per:
                        snap["curve"].append({"curve": "USD-SOFR-SYN", "tenor": t, "rate_pct": v, "as_of": month_end(mo).isoformat()})
            f = root / "daily" / per / f"mkt_{per}_v{ver}.json"
            write_json(f, snap)
            written.append(f)
    for dk in mk.decks:
        ts = f"{(dk['approved_at'] or dk['as_of'])}T08:00:00Z"
        st = "base" if ts <= hwm(p, "base") else "incremental"
        if st != stage:
            continue
        pts = [dict(x, series=SERIES.get(x["series"], x["series"])) for x in dk["points"]]
        f = root / "decks" / f"{dk['deck_id']}_v{dk['version']}.json"
        write_json(f, dict(dk, points=pts, published_at=ts))
        written.append(f)
    return written


def doc_files(w: World, nat: Native, root: Path, stage: str, extras: dict[str, Any]) -> list[Path]:
    p = w.p
    written: list[Path] = []
    docs = extras["documents"]
    root.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(root / "doc_meta.sqlite")
    con.execute("CREATE TABLE IF NOT EXISTS documents (doc_id TEXT, version INTEGER, doc_type TEXT, title TEXT, file_path TEXT, sha256 TEXT, "
                "size_bytes INTEGER, created_at TEXT, effective_date TEXT, status TEXT, label TEXT, changed_at TEXT, PRIMARY KEY (doc_id, version))")
    con.execute("CREATE TABLE IF NOT EXISTS document_links (doc_id TEXT, version INTEGER, source_id TEXT, ref_type TEXT, ref TEXT, "
                "changed_at TEXT, PRIMARY KEY (doc_id, version, source_id, ref_type, ref))")
    if stage == "base":
        con.execute("DELETE FROM documents")
        con.execute("DELETE FROM document_links")
    for d in docs:
        st = "base" if d["changed_at"] <= hwm(p, "base") else "incremental"
        if st != stage:
            continue
        rel = f"store/{d['doc_type']}/{d['doc_id']}_v{d['version']}.md"
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(d["body"], encoding="utf-8")
        written.append(f)
        con.execute("INSERT OR REPLACE INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (d["doc_id"], d["version"], d["doc_type"], d["title"], rel, sha256_file(f), f.stat().st_size, d["created"].isoformat(),
                     d["effective"].isoformat(), d["status"], d["label"], d["changed_at"]))
        for s, t, r in d["refs"]:
            con.execute("INSERT OR REPLACE INTO document_links VALUES (?,?,?,?,?,?)", (d["doc_id"], d["version"], s, t, r, d["changed_at"]))
    con.commit()
    con.close()
    return written


# ============================================================================== orchestration
def extras_for(w: World, nat: Native) -> dict[str, Any]:
    """Planning history, close records and other inert reference records derived from the world."""
    from . import extras as X  # noqa: PLC0415
    return X.build(w, nat)


SQLITE = {"SRC-ERP": erp_tables, "SRC-PROC": proc_tables, "SRC-CAPEX": capex_tables, "SRC-COMM": comm_tables}
FILES = {"SRC-HR": hr_files, "SRC-PROD": prod_files, "SRC-JV": jv_files, "SRC-MKT": mkt_files, "SRC-DOC": doc_files}


def publish(p: settings.Params, stage: str = "base", only: list[str] | None = None, world: World | None = None,
            verbose: bool = False) -> dict[str, Any]:
    """Write one stage of every (or the selected) source. Returns per-source counts and checksums."""
    if stage not in STAGES:
        raise SystemExit(f"stage must be one of {STAGES}")
    root = settings.ensure_tenant_root(p)
    w = world or World(p, verbose=verbose)
    _people_plan_cache(w)
    nat = Native(w.m, w.capex)
    w._ob_belnr = {d["belnr"] for d in w.led.docs if d["blart"] == "OB"}  # type: ignore[attr-defined]
    extras = extras_for(w, nat)
    extras["documents"] = build_documents(w, nat, extras["close"], extras["recon"])
    srcs = settings.sources()
    report: dict[str, Any] = {"stage": stage, "params": p.key(), "sources": {}}
    for sid, cfg in srcs.items():
        if only and sid not in only:
            continue
        target = p.path(cfg["path"])
        if sid in SQLITE:
            tables = SQLITE[sid](w, nat, extras)
            counts = write_sqlite(target, tables, p, stage)
            report["sources"][sid] = {"kind": "sqlite", "rows_written": counts, "sha256": sha256_file(target)}
        else:
            files = FILES[sid](w, nat, target, stage, extras)
            report["sources"][sid] = {"kind": cfg["kind"], "items_written": len(files)}
    if stage == "base" and not only:
        mdm = nat.mdm_rows()
        for kind, rows in mdm.items():
            write_csv(root / "mdm" / f"map_{kind}.csv", rows, ["source_id", "native_code", "master_id"])
        master_dump = {k: v for k, v in w.m.items()}
        write_json(root / "mdm" / "master.json", master_dump)
    report["calibration"] = w.calibration
    report["revisions"] = {k: v for k, v in extras.items() if k.endswith("_revision")}
    man_path = root / "generator_manifest.json"
    man = json.loads(man_path.read_text()) if man_path.exists() and stage != "base" else {"params": p.key(), "stages": {}}
    man["stages"][stage] = {"sources": report["sources"], "revisions": report["revisions"]}
    man["calibration"] = json.loads(json.dumps(w.calibration, default=str))
    man["control_totals"] = control_totals(w)
    write_json(man_path, man)
    return report


def control_totals(w: World) -> dict[str, Any]:
    gl_usd_debit = sum(x["usd"] for x in w.led.lines if x["usd"] > 0)
    return {"gl_documents": len(w.led.docs), "gl_lines": len(w.led.lines), "gl_debit_usd": amt(gl_usd_debit),
            "liftings": len(w.ops.liftings), "sales_invoices": len(w.ops.sales) + len(w.ops.mid_sales) + len(w.ops.product_sales),
            "purchase_orders": len(w.proc.pos), "goods_receipts": len(w.proc.grs), "vendor_invoices": len(w.proc.invoices),
            "afes": len(w.capex.afes), "positions": len(w.people.positions), "wells": len(w.m["well"]),
            "plan_lines": {k: len(v) for k, v in w.plans.items()},
            "fingerprint": sha256_text(stable_json([(x["entity"], x["belnr"], x["buzei"], x["acct"], x["amt"], x["usd"]) for x in w.led.lines]))}


__all__ = ["publish", "hwm", "io"]
