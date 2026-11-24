"""Procurement events: purchase requisitions, purchase orders (opex blanket POs per quarter and capex
contracts per AFE), goods/service receipts, vendor invoices (PO-based and direct) and project allocations.

Commitment-consumption policy (FINANCIAL_LOGIC.md §6): the GL actual is recognised at goods/service receipt
(GR). A PO line's open commitment = net value - GR value, and it is zero once the line is flagged final
delivery. Vendor invoices clear GR/IR and never create a second actual; direct (non-PO) invoices are the
actual themselves and never carry a commitment.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from .. import settings
from ..util import add_months, cents, month_end, months, period, pick, rint, rnd, split_int
from .costs import COST_LINES, TERMINAL_FEE_USD_BBL, actual_c, plan_c

CUTOFF = date(2026, 10, 1)


def quarter_start(d: date) -> date:
    return date(d.year, 3 * ((d.month - 1) // 3) + 1, 1)


class Procurement:
    def __init__(self, p: settings.Params, m: dict[str, list[dict[str, Any]]]):
        self.p, self.m = p, m
        self.last_day = p.as_of - timedelta(days=1)
        self.sup_by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for s in m["supplier"]:
            self.sup_by_cat[s["category"]].append(s)
        self.ent = {e["id"]: e for e in m["entity"]}
        self.prs, self.pos, self.lines, self.grs, self.invoices, self.alloc = [], [], [], [], [], []
        self._po_seq: dict[str, int] = defaultdict(int)
        self._ln_seq: dict[str, int] = defaultdict(int)
        self.po_by_id: dict[str, dict[str, Any]] = {}

    def supplier(self, cat: str, ent: str, *keys: Any) -> dict[str, Any]:
        country = self.ent[ent]["country"]
        cands = [s for s in self.sup_by_cat[cat] if s["country"] == country] or self.sup_by_cat[cat]
        return pick(cands, "sup", cat, ent, *keys)

    def new_po(self, ent: str, sup: dict[str, Any], ccy: str, created: date, kind: str, text: str) -> dict[str, Any]:
        org = self.ent[ent]["proc"]
        self._po_seq[org] += 1
        po_id = f"PO-{org[4:]}-{created:%y}{self._po_seq[org]:05d}"
        pr_id = f"PR-{org[4:]}-{created:%y}{self._po_seq[org]:05d}"
        self.prs.append({"pr_id": pr_id, "entity": ent, "created": created - timedelta(days=7), "text": text, "status": "converted"})
        po = {"po_id": po_id, "pr_id": pr_id, "entity": ent, "supplier": sup["id"], "ccy": ccy, "created": created,
              "kind": kind, "text": text, "changed_at": created}
        self.pos.append(po)
        self.po_by_id[po_id] = po
        return po

    def add_line(self, po: dict[str, Any], account: str, cc: str | None, value_c: int, afe: str | None = None,
                 wbs: str | None = None, pc: str | None = None, text: str = "") -> dict[str, Any]:
        self._ln_seq[po["po_id"]] += 1
        n = self._ln_seq[po["po_id"]]
        ln = {"po_line_id": f"{po['po_id']}-{n:02d}", "po_id": po["po_id"], "entity": po["entity"], "account": account, "cc": cc,
              "pc": pc, "afe": afe, "wbs": wbs, "value_c": value_c, "ccy": po["ccy"], "final": False, "closed_on": None,
              "text": text, "changed_at": po["created"]}
        self.lines.append(ln)
        if afe:
            self.alloc.append({"po_line_id": ln["po_line_id"], "afe": afe, "wbs": wbs, "share": 1.0})
        return ln

    def add_gr(self, ln: dict[str, Any], d: date, amount_c: int) -> dict[str, Any] | None:
        if amount_c <= 0 or d > self.last_day:
            return None
        gr = {"gr_id": f"GR-{ln['po_line_id'][3:]}-{d:%y%m%d}", "po_line_id": ln["po_line_id"], "po_id": ln["po_id"],
              "entity": ln["entity"], "date": d, "amount_c": amount_c, "ccy": ln["ccy"], "account": ln["account"], "cc": ln["cc"],
              "pc": ln["pc"], "afe": ln["afe"], "wbs": ln["wbs"], "posted_at": d + timedelta(days=1)}
        self.grs.append(gr)
        inv_d = d + timedelta(days=rint(5, 20, "invlag", gr["gr_id"]))
        if d < self.p.history_start:
            inv_d = min(inv_d, self.p.history_start - timedelta(days=1))
        if inv_d <= self.last_day:
            po = self.po_by_id[ln["po_id"]]
            self.invoices.append({"inv_id": f"VI-{len(self.invoices) + 1:07d}", "supplier": po["supplier"], "entity": ln["entity"],
                                  "vendor_ref": f"{po['supplier'][-4:]}/{inv_d:%y}/{rint(1000, 99999, 'vref', gr['gr_id'])}",
                                  "po_id": ln["po_id"], "po_line_id": ln["po_line_id"], "gr_id": gr["gr_id"], "date": inv_d,
                                  "amount_c": amount_c, "ccy": ln["ccy"], "account": None, "cc": ln["cc"], "capital": bool(ln["afe"]) and ln["account"] == "150200",
                                  "status": "posted", "due": inv_d + timedelta(days=30)})
        return gr

    # ----------------------------------------------------------------------------------------------
    def build_opex(self) -> None:
        split = int(self.p.prof["po_split"])
        for ent, lines in COST_LINES.items():
            for key, acct, fn, ccy, base, route, cat in lines:
                if route != "po":
                    continue
                cc = f"CC-{ent}-{fn}"
                for q in months(quarter_start(self.p.history_start), self.last_day)[::3]:
                    qms = months(q, add_months(q, 2))
                    act = {mo: actual_c(base, mo, ent, key) for mo in qms}
                    plan = {mo: plan_c(base, mo.year, ent, key) for mo in qms}
                    w = [1.0 + rnd("pow", ent, key, q, i) for i in range(split)]
                    vals = split_int(sum(int(max(act[mo], plan[mo]) * 1.04) for mo in qms), w)
                    for i in range(split):
                        sup = self.supplier(cat, ent, key, q, i)
                        po = self.new_po(ent, sup, ccy, q - timedelta(days=5), "opex", f"{key} blanket order {period(q)}")
                        ln = self.add_line(po, acct, cc, vals[i], text=f"{key} services {period(q)}")
                        for mo in qms:
                            gd = month_end(mo) - timedelta(days=rint(0, 3, "grd", po["po_id"], mo))
                            if mo >= self.p.history_start:
                                self.add_gr(ln, gd, split_int(act[mo], w)[i])
                        if month_end(qms[-1]) < self.last_day:
                            ln["final"], ln["closed_on"] = True, month_end(qms[-1]) + timedelta(days=10)
                            ln["changed_at"] = ln["closed_on"]

    def build_direct(self) -> None:
        for ent, lines in COST_LINES.items():
            for key, acct, fn, ccy, base, route, cat in lines:
                if route != "direct":
                    continue
                n = int(self.p.prof["gl_split"])  # invoices per cost line and month (amount split exactly)
                for mo in months(self.p.history_start, self.last_day):
                    parts = split_int(actual_c(base, mo, ent, key), [1.0 + rnd("dsw", ent, key, mo, k) for k in range(n)])
                    for k, amt in enumerate(parts):
                        d = mo.replace(day=20 + rint(0, 6, "dinv", ent, key, mo, k))
                        if d > self.last_day:
                            continue
                        sup = self.supplier(cat, ent, key, k)
                        self.invoices.append({"inv_id": f"VI-{len(self.invoices) + 1:07d}", "supplier": sup["id"], "entity": ent,
                                              "vendor_ref": f"{sup['id'][-4:]}/{d:%y}/{rint(1000, 99999, 'vref', ent, key, mo, k)}",
                                              "po_id": None, "po_line_id": None, "gr_id": None, "date": d, "amount_c": amt,
                                              "ccy": ccy, "account": acct, "cc": f"CC-{ent}-{fn}", "capital": False, "status": "posted",
                                              "due": d + timedelta(days=30)})

    def build_terminal_fees(self, liftings: list[dict[str, Any]], field_entity: dict[str, str]) -> None:
        for lf in liftings:
            rate = TERMINAL_FEE_USD_BBL.get(lf["field"])
            d = lf["bl_date"] + timedelta(days=2)
            if rate is None or d > self.last_day or lf["bl_date"] < self.p.history_start:
                continue
            ent = field_entity[lf["field"]]
            sup = self.supplier("TERMINAL", ent, lf["field"])
            self.invoices.append({"inv_id": f"VI-{len(self.invoices) + 1:07d}", "supplier": sup["id"], "entity": ent,
                                  "vendor_ref": f"TRM/{lf['lifting_id']}", "po_id": None, "po_line_id": None, "gr_id": None,
                                  "date": d, "amount_c": cents(lf["qty_bbl"] * rate), "ccy": "USD", "account": "510500",
                                  "cc": f"CC-{ent}-OPS", "capital": False, "status": "posted", "due": d + timedelta(days=30),
                                  "lifting_id": lf["lifting_id"], "pc": f"PC-{lf['field']}"})

    def build_capex(self, capex: Any, only: str | None = None) -> None:
        split = int(self.p.prof["po_split"])
        for a in capex.afes:
            if a["jv"]:
                continue  # non-operated capital is billed through the JIB
            if (only and a["id"] != only) or (a["expensed"] and a.get("fixed_spend_c") is None):
                continue
            spend = [s for s in capex.spend if s["afe"] == a["id"]]
            total_act = sum(s["amount_c"] for s in spend)
            commit_target = max(int(a["approved_c"] * (0.75 + 0.2 * rnd("cmt", a["id"]))), int(total_act * 1.02))
            n = 1 if a["expensed"] else max(1, min(3, split))
            w = [1.0 + rnd("cpw", a["id"], i) for i in range(n)]
            vals = split_int(commit_target, w)
            ccy = "EUR" if a["entity"] == "NEG-015" else "USD"
            acct = "510200" if a["expensed"] else "150200"
            cc = f"CC-{a['entity']}-WELLS" if a["expensed"] else None
            pc = f"PC-{a['asset']}" if a["asset"] else f"PC-{a['entity']}-GEN"
            created = max(a["approved_on"] + timedelta(days=10), self.p.history_start) if a["approved_on"] >= self.p.history_start else a["approved_on"] + timedelta(days=10)
            if created > self.last_day:
                continue
            for i in range(n):
                sup = self.supplier(a["supplier_cat"], a["entity"], a["id"], i)
                if a["expensed"]:
                    sup = self.supplier("WELLSVC", a["entity"], "fixture")
                po = self.new_po(a["entity"], sup, ccy, created, "capex", f"{a['native']} {a['title'][:40]}")
                ln = self.add_line(po, acct, cc, self._ccy_value(vals[i], ccy), afe=a["id"], wbs=a["wbs_master"], pc=pc,
                                   text=a["title"][:60])
                for s in spend:
                    if s["kind"] != "actual":
                        continue
                    amt = split_int(s["amount_c"], w)[i]
                    gd = month_end(s["month"]) - timedelta(days=rint(1, 6, "cgrd", a["id"], s["period"], i))
                    if a["expensed"]:
                        gd = date(2026, 10, 20)
                    self.add_gr(ln, gd, self._ccy_value(amt, ccy))
                if a["status"] == "closed":
                    ln["final"], ln["closed_on"] = True, a["end"] + timedelta(days=20)
                    ln["changed_at"] = ln["closed_on"]

    @staticmethod
    def _ccy_value(usd_c: int, ccy: str) -> int:
        # Capex AFEs are budgeted in USD; EUR contracts are sized at the planning rate 1.12 USD/EUR.
        return usd_c if ccy == "USD" else int(round(usd_c / 1.12))

    def knob(self, ent: str, cat: str, acct: str, cc: str, ccy: str, amount_c: int, gr_date: date, text: str,
             afe: Any = None) -> dict[str, Any]:
        """A calibration receipt (fixture A): a real PO, line and service receipt with the solved amount."""
        sup = self.supplier(cat, ent, "fixture", text)
        po = self.new_po(ent, sup, ccy, gr_date - timedelta(days=4), "capex" if afe else "opex", text)
        ln = self.add_line(po, acct, cc, amount_c, afe=afe["id"] if afe else None, wbs=afe["wbs_master"] if afe else None,
                           pc=f"PC-{afe['asset']}" if afe else None, text=text)
        gr = self.add_gr(ln, gr_date, amount_c)
        return {"po": po, "line": ln, "gr": gr}

    def open_commitments(self) -> list[dict[str, Any]]:
        got: dict[str, int] = defaultdict(int)
        for g in self.grs:
            got[g["po_line_id"]] += g["amount_c"]
        out = []
        for ln in self.lines:
            open_c = 0 if ln["final"] else max(0, ln["value_c"] - got[ln["po_line_id"]])
            out.append({"po_line_id": ln["po_line_id"], "entity": ln["entity"], "afe": ln["afe"], "ccy": ln["ccy"],
                        "value_c": ln["value_c"], "received_c": got[ln["po_line_id"]], "open_c": open_c})
        return out
