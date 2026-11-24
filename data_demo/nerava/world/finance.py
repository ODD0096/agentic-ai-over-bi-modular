"""The general ledger and the plan versions.

Every GL document balances in the transaction currency. Each line is translated to the entity's functional
currency and to USD with the dated market rate (same day, else the latest rate up to 3 days earlier); the
balance-sheet line of a document absorbs translation rounding so documents also balance in LC and USD.
Plan lines carry their transaction currency, the version's planning rate and the resulting USD amount.
Sign convention everywhere: debit positive, credit negative.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Iterable

from .. import settings
from ..util import cents, days, month_end, months, period, rnd, rnorm, sha256_text, stable_json
from . import costs as C
from .market import Market
from .ops import HV, Ops

UPSTREAM = ["NEG-002", "NEG-003", "NEG-007", "NEG-008", "NEG-010"]
MAIN_PC = {"NEG-002": "PC-FLD-UAE-A", "NEG-003": "PC-FLD-UAE-B", "NEG-008": "PC-FLD-OMN-A", "NEG-010": "PC-FLD-QAT-JV",
           "NEG-004": "PC-FAC-GP-AE", "NEG-009": "PC-FAC-PL-OM", "NEG-015": "PC-FAC-REF-NL"}


def main_pc(ent: str) -> str:
    return MAIN_PC.get(ent, f"PC-{ent}-GEN")


class Ledger:
    def __init__(self, p: settings.Params, m: dict[str, list[dict[str, Any]]], mk: Market):
        self.p, self.m, self.mk = p, m, mk
        self.ent = {e["id"]: e for e in m["entity"]}
        self.kind = {a["erp"]: a["kind"] for a in m["account"]}
        self.docs: list[dict[str, Any]] = []
        self.lines: list[dict[str, Any]] = []
        self._seq: dict[tuple[str, int], int] = defaultdict(int)

    def post(self, entity: str, budat: date, blart: str, xblnr: str, ccy: str, lines: list[dict[str, Any]],
             cpudt: date | None = None, text: str = "", src: str = "ERP") -> dict[str, Any]:
        assert sum(x["amt"] for x in lines) == 0, (entity, xblnr, [x["amt"] for x in lines])
        lccy = self.ent[entity]["ccy"]
        rate = self.mk.fx_rate(ccy, budat)
        lrate = self.mk.fx_rate(lccy, budat)
        bal = max(i for i, x in enumerate(lines) if self.kind[x["acct"]] == "BS")
        su = sl = 0
        out = []
        for i, x in enumerate(lines):
            usd = cents(x["amt"] / 100 * rate)
            lc = x["amt"] if lccy == ccy else (usd if lccy == "USD" else cents(x["amt"] / 100 * rate / lrate))
            out.append(dict(x, usd=usd, lc=lc))
            if i != bal:
                su += usd
                sl += lc
        out[bal]["usd"], out[bal]["lc"] = -su, -sl
        self._seq[(entity, budat.year)] += 1
        belnr = f"{self.ent[entity]['erp'][0]}{self._seq[(entity, budat.year)]:09d}"
        cpd = cpudt or (budat + timedelta(days=int(rnd("lag", entity, xblnr) * 2)))
        doc = {"entity": entity, "belnr": belnr, "year": budat.year, "month": budat.month, "budat": budat, "bldat": budat,
               "blart": blart, "ccy": ccy, "xblnr": xblnr, "text": text, "cpudt": cpd, "src": src, "rate": rate}
        self.docs.append(doc)
        for k, x in enumerate(out, start=1):
            self.lines.append({"entity": entity, "belnr": belnr, "year": budat.year, "month": budat.month, "budat": budat,
                               "buzei": k, "acct": x["acct"], "amt": x["amt"], "ccy": ccy, "lc": x["lc"], "lccy": lccy,
                               "usd": x["usd"], "rate": rate, "cc": x.get("cc"), "pc": x.get("pc"), "partner": x.get("partner"),
                               "vendor": x.get("vendor"), "customer": x.get("customer"), "wbs": x.get("wbs"),
                               "qty": x.get("qty"), "unit": x.get("unit"), "product": x.get("product"),
                               "zuonr": x.get("zuonr") or xblnr, "cpudt": cpd})
        return doc


def L(acct: str, amt: int, **kw: Any) -> dict[str, Any]:
    return dict(kw, acct=acct, amt=amt)


def ic_customer(cust: str) -> str | None:
    return cust[3:] if cust.startswith("IC-") else None


# --------------------------------------------------------------------------------------------- actual postings
def post_opening(led: Ledger, p: settings.Params, capex: Any) -> None:
    d = p.history_start
    pre_auc: dict[str, dict[str, int]] = defaultdict(dict)
    for s in capex.spend:
        a = next(x for x in capex.afes if x["id"] == s["afe"])
        if s["kind"] == "actual" and s["month"] < d and not a["expensed"]:
            pre_auc[a["entity"]][a["wbs_master"]] = pre_auc[a["entity"]].get(a["wbs_master"], 0) + s["amount_c"]
    for e in led.m["entity"]:
        eid, ccy = e["id"], e["ccy"]
        k = led.mk.fx_rate(ccy, d)
        def lc(usd: float) -> int:
            return cents(usd / k)
        ppe = {"SEG-UP": 4.0e9, "SEG-MID": 1.2e9, "SEG-DOWN": 0.8e9, "SEG-CORP": 0.05e9}[e["segment"]] * (0.5 + rnd("ppe", eid))
        cash = 1.5e8 * (0.3 + rnd("cash", eid))
        lines = [L("150100", lc(ppe), pc=main_pc(eid)), L("100100", lc(cash))]
        for wbs, usd_c in sorted(pre_auc[eid].items()):
            lines.append(L("150200", lc(usd_c / 100), wbs=wbs, pc=main_pc(eid)))
        if eid == "NEG-012":
            lines.append(L("210100", -lc(C.DEBT_USD)))
        lines.append(L("300100", -lc(1e8)))
        lines.append(L("300200", -sum(x["amt"] for x in lines)))
        led.post(eid, d, "OB", f"OB-{eid}-{d:%Y%m}", ccy, lines, cpudt=d, text="Opening balance (horizon start)")


def post_sales(led: Ledger, sales: Iterable[dict[str, Any]], seller_acct: dict[str, tuple[str, str]],
               buyer_acct: dict[str, str]) -> None:
    """Seller: Dr AR / Cr revenue (qty, unit, product). IC buyer: Dr purchase cost / Cr IC payable, same date."""
    for s in sales:
        if s["date"] < led.p.history_start:
            continue
        ic = ic_customer(s["customer"])
        third, icacct = seller_acct[s["product"] if s.get("kind") in (None, "gas", "ngl") else s["kind"]]
        rev = icacct if ic else third
        pc = f"PC-{s['field']}" if s.get("field") else main_pc(s["entity"])
        q = dict(qty=s["qty"], unit=s["unit"], product=s["product"])
        led.post(s["entity"], s["date"], "RV", s["invoice_id"], s["ccy"], [
            L(rev, -s["amount_c"], pc=pc, customer=s["customer"], partner=ic, **q),
            L("110200" if ic else "110100", s["amount_c"], customer=s["customer"], partner=ic)])
        if ic:
            led.post(ic, s["date"], "RE", s["invoice_id"], s["ccy"], [
                L(buyer_acct[s["product"] if s.get("kind") in (None, "gas", "ngl") else s["kind"]], s["amount_c"],
                  pc=main_pc(ic), partner=s["entity"], cc=_ops_cc(ic), **q),
                L("200200", -s["amount_c"], partner=s["entity"], vendor=f"IC-{s['entity']}")], text="IC purchase")


def _ops_cc(ent: str) -> str:
    return {"NEG-004": "CC-NEG-004-PLANT", "NEG-008": "CC-NEG-008-OPS", "NEG-015": "CC-NEG-015-REFOPS",
            "NEG-016": "CC-NEG-016-SALES", "NEG-003": "CC-NEG-003-OPS", "NEG-002": "CC-NEG-002-OPS"}.get(ent, f"CC-{ent}-ADMIN")


def post_crude_purchases(led: Ledger, receipts: list[dict[str, Any]]) -> None:
    for r in receipts:
        if r["source"] != "3P" or r["bl_date"] < led.p.history_start:
            continue
        led.post("NEG-015", r["bl_date"], "RE", r["invoice_ref"], "USD", [
            L("500100", r["amount_c"], cc="CC-NEG-015-REFOPS", pc="PC-FAC-REF-NL", qty=r["qty_bbl"], unit="BBL", product="PRD-CRUDE"),
            L("200100", -r["amount_c"], vendor=r["seller"])], text="Crude cargo purchase")


def post_procurement(led: Ledger, proc: Any) -> None:
    hs = led.p.history_start
    gr_date = {g["gr_id"]: g["date"] for g in proc.grs}
    for g in proc.grs:
        if g["date"] < hs:
            continue
        capital = g["account"] == "150200"
        led.post(g["entity"], g["date"], "WE", g["gr_id"], g["ccy"], [
            L(g["account"], g["amount_c"], cc=g["cc"], pc=g["pc"] or main_pc(g["entity"]), wbs=g["wbs"], zuonr=g["po_line_id"]),
            L("200310" if capital else "200300", -g["amount_c"], zuonr=g["po_line_id"])],
            cpudt=g["posted_at"], src="PROC")
    for inv in proc.invoices:
        if inv["date"] < hs or (inv["gr_id"] and gr_date[inv["gr_id"]] < hs):
            continue
        if inv["gr_id"]:
            grir, ap = ("200310", "200110") if inv["capital"] else ("200300", "200100")
            lines = [L(grir, inv["amount_c"], zuonr=inv["po_line_id"]), L(ap, -inv["amount_c"], vendor=inv["supplier"])]
        else:
            lines = [L(inv["account"], inv["amount_c"], cc=inv["cc"], pc=inv.get("pc") or main_pc(inv["entity"])),
                     L("200100", -inv["amount_c"], vendor=inv["supplier"])]
        led.post(inv["entity"], inv["date"], "RE" if inv["gr_id"] else "KR", inv["inv_id"], inv["ccy"], lines,
                 cpudt=inv["date"] + timedelta(days=1), src="PROC")


def post_payroll(led: Ledger, people: Any, mo: date, overrides: dict[str, float] | None = None) -> dict[str, dict[str, Any]]:
    pr = people.payroll_actual(mo)
    by_ent: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in pr.values():
        by_ent[r["entity"]].append(r)
    d = month_end(mo)
    if d >= led.p.as_of:
        return pr
    for ent, rows in sorted(by_ent.items()):
        lines = []
        for r in sorted(rows, key=lambda x: x["cc"]):
            lines += [L("520100", r["base_c"], cc=r["cc"], pc=main_pc(ent)), L("520110", r["allow_c"], cc=r["cc"], pc=main_pc(ent))]
        tot = sum(x["amt"] for x in lines)
        lines.append(L("200400", -tot))
        ccy = rows[0]["ccy"]
        led.post(ent, d, "PR", f"PAY-{ent}-{mo:%Y%m}", ccy, lines, cpudt=d, src="HR")
        led.post(ent, d, "PZ", f"PAYM-{ent}-{mo:%Y%m}", ccy, [L("200400", tot), L("100100", -tot)], cpudt=d)
    return pr


def post_ic_fees(led: Ledger, mo: date) -> None:
    d = month_end(mo)
    if d >= led.p.as_of:
        return
    for seller, buyer, rev, cost, ccy, base, sfn, bfn in C.IC_FEES:
        amt = cents(base * 1.03 ** (mo.year - 2026))
        x = f"ICF-{seller[-3:]}-{buyer[-3:]}-{mo:%Y%m}"
        led.post(seller, d, "IC", x, ccy, [L(rev, -amt, cc=f"CC-{seller}-{sfn}", pc=main_pc(seller), partner=buyer, customer=f"IC-{buyer}"),
                                            L("110200", amt, partner=buyer, customer=f"IC-{buyer}")], cpudt=d)
        bd = d
        if (seller, buyer, mo) == ("NEG-006", "NEG-016", date(2026, 10, 1)):
            bd = date(2026, 11, 3)  # fixture C: the buyer books the Oct fee in November (IC in transit at close)
        led.post(buyer, bd, "IC", x, ccy, [L(cost, amt, cc=f"CC-{buyer}-{bfn}", pc=main_pc(buyer), partner=seller),
                                           L("200200", -amt, partner=seller, vendor=f"IC-{seller}")], cpudt=bd)
    for seller, cust, ccy, base, fn in C.THIRD_PARTY_SERVICES:
        amt = cents(base * 1.03 ** (mo.year - 2026) * (1 + 0.05 * rnorm("svc", seller, cust, mo)))
        led.post(seller, d, "RV", f"SVC-{seller[-3:]}-{cust[-2:]}-{mo:%Y%m}", ccy,
                 [L("400500", -amt, cc=f"CC-{seller}-{fn}", pc=main_pc(seller), customer=cust), L("110100", amt, customer=cust)], cpudt=d)


def post_marketing_fees(led: Ledger, sales: list[dict[str, Any]], mo: date) -> None:
    d = month_end(mo)
    if d >= led.p.as_of:
        return
    vol: dict[str, int] = defaultdict(int)
    for s in sales:
        if s["product"] == "PRD-CRUDE" and s["date"].year == mo.year and s["date"].month == mo.month:
            vol[s["entity"]] += s["qty"]
    for ent, q in sorted(vol.items()):
        amt = cents(q * C.MARKETING_FEE_USD_BBL)
        x = f"MKF-{ent[-3:]}-{mo:%Y%m}"
        led.post("NEG-005", d, "IC", x, "USD", [L("400600", -amt, cc="CC-NEG-005-TRADE", pc=main_pc("NEG-005"), partner=ent,
                                                   customer=f"IC-{ent}", qty=q, unit="BBL", product="PRD-CRUDE"),
                                                 L("110200", amt, partner=ent, customer=f"IC-{ent}")], cpudt=d)
        led.post(ent, d, "IC", x, "USD", [L("510600", amt, cc=f"CC-{ent}-ADMIN", pc=main_pc(ent), partner="NEG-005", qty=q,
                                            unit="BBL", product="PRD-CRUDE"),
                                          L("200200", -amt, partner="NEG-005", vendor="IC-NEG-005")], cpudt=d)


def post_jv(led: Ledger, jv: Any, capex: Any) -> None:
    wbs_by_native = {a["native"]: a["wbs_master"] for a in capex.afes}
    by: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for x in jv.jib:
        by[(x["jv"], x["period"])].append(x)
    calls = {(c["jv"], c["period"]): c for c in jv.cash_calls}
    jvm = {j["id"]: j for j in led.m["jv"]}
    for (jid, per), rows in sorted(by.items()):
        j = jvm[jid]
        ent = j["neg_entity"]
        y, mth = int(per[:4]), int(per[5:])
        mo = date(y, mth, 1)
        if mo < led.p.history_start:
            continue
        cc = f"CC-{ent}-JVMGT"
        pc = f"PC-{j['field']}"
        lines = []
        for r in rows:
            if r["capital"]:
                lines.append(L("150200", r["share_c"], pc=pc, wbs=wbs_by_native.get(r["afe_ref"]) or f"NEG-WBS-{jid}-CAP",
                               zuonr=f"{jid}/{per}/{r['cost_code']}"))
            else:
                lines.append(L("510400", r["share_c"], cc=cc, pc=pc, zuonr=f"{jid}/{per}/{r['cost_code']}"))
        billed = sum(r["share_c"] for r in rows)
        vendor = f"NEG-SUP-{j['operator']}"
        lines.append(L("200100", -billed, vendor=vendor))
        bdate = rows[0]["billing_date"]
        led.post(ent, month_end(mo), "JB", f"JIB-{j['operator']}-{mo:%Y%m}", "USD", lines, cpudt=bdate, src="JV")
        c = calls[(jid, per)]
        led.post(ent, mo, "JC", c["cash_call_id"], "USD", [L("130100", c["called_c"], zuonr=c["cash_call_id"]),
                                                            L("100100", -c["called_c"])], cpudt=mo, src="JV")
        net = billed - c["called_c"]
        led.post(ent, bdate, "JS", f"JSET-{j['operator']}-{mo:%Y%m}", "USD",
                 [L("200100", billed, vendor=vendor), L("130100", -c["called_c"]), L("100100", -net)], cpudt=bdate, src="JV")


def post_dda_interest(led: Ledger, ops: Ops, mo: date) -> None:
    d = month_end(mo)
    if d >= led.p.as_of:
        return
    ent_boe: dict[str, float] = defaultdict(float)
    for fid, f in ops.fields.items():
        for dd in days(mo, d):
            r = ops.fd[(fid, dd)]
            ent_boe[f["entity"]] += r["net_oil_bbl"] + r["net_gas_mscf"] / 6
    amounts = {e: v * C.DDA_USD_BOE for e, v in ent_boe.items()}
    amounts.update({e: v for e, v in C.DDA_FIXED_USD.items()})
    for ent, usd in sorted(amounts.items()):
        ccy = led.ent[ent]["ccy"]
        amt = cents(usd / led.mk.fx_rate(ccy, d))
        led.post(ent, d, "AF", f"DDA-{ent}-{mo:%Y%m}", ccy, [L("600100", amt, pc=main_pc(ent)), L("150900", -amt)], cpudt=d)
    amt = cents(C.DEBT_USD * C.INTEREST_RATE / 12)
    led.post("NEG-012", d, "ZI", f"INT-012-{mo:%Y%m}", "USD", [L("610100", amt, cc="CC-NEG-012-TREAS", pc=main_pc("NEG-012")),
                                                                L("200400", -amt)], cpudt=d)


def post_suspense(led: Ledger) -> str | None:
    """Fixture C: an October invoice from the shared-services IT vendor parked on the unallocated clearing account."""
    if date(2026, 10, 1) < led.p.history_start:
        return None
    vendor = next(s["id"] for s in led.m["supplier"] if s["category"] == "IT" and s["country"] == "AE")
    led.post("NEG-006", date(2026, 10, 29), "SA", "MJ-2026-10-0042", "AED",
             [L("599990", 154_250_000, cc="CC-NEG-006-IT", pc=main_pc("NEG-006"), zuonr="UNALLOC-IT-2610"),
              L("200100", -154_250_000, vendor=vendor)], cpudt=date(2026, 10, 30), text="IT licence true-up awaiting cost-centre split")
    return vendor


def post_payments(led: Ledger, invoices: list[dict[str, Any]]) -> None:
    hs = led.p.history_start
    last = led.p.as_of - timedelta(days=1)
    pending = sorted([i for i in invoices if i["date"] >= hs], key=lambda x: (x["entity"], x["due"], x["inv_id"]))
    by_ent: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for i in pending:
        by_ent[i["entity"]].append(i)
    for ent, invs in sorted(by_ent.items()):
        runs = sorted({d for mo in months(hs, last) for d in (mo.replace(day=15), month_end(mo)) if d <= last})
        k = 0
        for rd in runs:
            due = []
            while k < len(invs) and invs[k]["due"] <= rd:
                due.append(invs[k])
                k += 1
            by_ccy: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for i in due:
                if i.get("gr_skip"):
                    continue
                by_ccy[i["ccy"]].append(i)
            for ccy, items in sorted(by_ccy.items()):
                agg: dict[tuple[str, str], int] = defaultdict(int)
                for i in items:
                    agg[(i["supplier"], "200110" if i["capital"] else "200100")] += i["amount_c"]
                lines = [L(acct, amt, vendor=sup) for (sup, acct), amt in sorted(agg.items())]
                tot = sum(x["amt"] for x in lines)
                lines.append(L("100100", -tot))
                for i in items:
                    i["paid_on"] = rd
                led.post(ent, rd, "KZ", f"PAYRUN-{ent[-3:]}-{rd:%Y%m%d}-{ccy}", ccy, lines, cpudt=rd)


def post_receipts(led: Ledger, sales: list[dict[str, Any]]) -> None:
    last = led.p.as_of - timedelta(days=1)
    for s in sales:
        if s["date"] < led.p.history_start or s["customer"].startswith("IC-"):
            continue
        late = 15 if rnd("late", s["invoice_id"]) < 0.08 else 0
        rd = s["date"] + timedelta(days=30 + late)
        if rd > last:
            continue
        led.post(s["entity"], rd, "DZ", f"RCPT-{s['invoice_id']}", s["ccy"], [L("100100", s["amount_c"]),
                                                                              L("110100", -s["amount_c"], customer=s["customer"])], cpudt=rd)


def post_ic_settlements(led: Ledger) -> None:
    """Each IC invoice is settled in cash 20 days after the seller's posting date (both sides, same date and amount)."""
    last = led.p.as_of - timedelta(days=1)
    seller_lines = [x for x in led.lines if x["acct"] == "110200" and x["partner"] and x["amt"] > 0]
    booked = {(x["entity"], x["zuonr"]) for x in led.lines if x["acct"] == "200200" and x["amt"] < 0}
    for x in sorted(seller_lines, key=lambda r: (r["budat"], r["entity"], r["belnr"])):
        sd = x["budat"] + timedelta(days=20)
        if sd > last or (x["partner"], x["zuonr"]) not in booked:
            continue
        ref = f"ICS-{x['zuonr']}"[:40]
        led.post(x["partner"], sd, "ZP", ref, x["ccy"], [L("200200", x["amt"], partner=x["entity"], vendor=f"IC-{x['entity']}"),
                                                       L("100100", -x["amt"])], cpudt=sd)
        led.post(x["entity"], sd, "ZP", ref, x["ccy"], [L("100100", x["amt"]), L("110200", -x["amt"], partner=x["partner"],
                                                                                 customer=f"IC-{x['partner']}")], cpudt=sd)


def post_dividends(led: Ledger) -> None:
    """Quarter-end dividends: every subsidiary pays 80% of its cash above USD 50m to NEG-001, which distributes the same
    amount to its (external, fictional) shareholders. Below EBITDA; historical records only."""
    last = led.p.as_of - timedelta(days=1)
    for q in [mo for mo in months(led.p.history_start, last) if mo.month in (3, 6, 9, 12)]:
        d = month_end(q)
        if d > last:
            continue
        cash: dict[str, int] = defaultdict(int)
        for x in led.lines:
            if x["acct"] == "100100" and x["budat"] <= d:
                cash[x["entity"]] += x["usd"]
        total = 0
        for e in sorted(led.ent):
            if e == "NEG-001":
                continue
            excess = cash[e] - 5_000_000_000
            if excess <= 0:
                continue
            usd = int(excess * 0.8)
            ccy = led.ent[e]["ccy"]
            amt = cents(usd / 100 / led.mk.fx_rate(ccy, d))
            if amt <= 0:
                continue
            ref = f"DIV-{e[-3:]}-{d:%Y%m}"
            led.post(e, d, "DV", ref, ccy, [L("300200", amt, partner="NEG-001"), L("100100", -amt)], cpudt=d)
            led.post("NEG-001", d, "DV", ref, ccy, [L("100100", amt), L("610200", -amt, partner=e, pc=main_pc("NEG-001"))], cpudt=d)
            total += cents(amt / 100 * led.mk.fx_rate(ccy, d))
        if total > 0:
            a = cents(total / 100 / led.mk.fx_rate("AED", d))
            led.post("NEG-001", d, "DV", f"DIST-001-{d:%Y%m}", "AED", [L("300200", a), L("100100", -a)], cpudt=d,
                     text="distribution to shareholders (fictional)")


# --------------------------------------------------------------------------------------------- plans
class Planner:
    """Plan lines for a version: revenue from plan volumes x deck prices; costs from the cost model; payroll
    from the HR plan; JV from the operator budget; capex from AFE phasing; FX at the deck's planning rates."""

    def __init__(self, p: settings.Params, m: dict[str, Any], mk: Market, ops: Ops, people: Any, jv: Any, capex: Any):
        self.p, self.m, self.mk, self.ops, self.people, self.jv, self.capex = p, m, mk, ops, people, jv, capex
        self.ent = {e["id"]: e for e in m["entity"]}
        self.cfg = settings.company()

    def rates(self, deck: str, year: int) -> dict[str, float]:
        r = {"USD": 1.0}
        for c in ("EUR", "GBP", "AED", "OMR", "QAR"):
            r[c] = self.mk.deck_value(deck, f"FX_{c}USD", year)
        return r

    def line(self, out: list[dict[str, Any]], version: str, ent: str, mo: date, acct: str, ccy: str, amt: int, rates: dict[str, float],
             cc: str | None = None, pc: str | None = None, wbs: str | None = None, qty: int | None = None, unit: str | None = None,
             product: str | None = None) -> None:
        if amt == 0:
            return
        usd = cents(amt / 100 * rates[ccy])
        lccy = self.ent[ent]["ccy"]
        lc = amt if lccy == ccy else cents(amt / 100 * rates[ccy] / rates[lccy])
        out.append({"version": version, "entity": ent, "year": mo.year, "month": mo.month, "acct": acct, "cc": cc,
                    "pc": pc or main_pc(ent), "wbs": wbs, "ccy": ccy, "amt": amt, "rate": rates[ccy], "usd": usd, "lc": lc,
                    "lccy": lccy, "qty": qty, "unit": unit, "product": product})

    def field_prices(self, deck: str, year: int) -> dict[str, float]:
        brent = self.mk.deck_value(deck, "BRENT", year)
        return {fid: round(brent + self.mk.deck_value(deck, f"OSP_{f['grade']}", year), 4) for fid, f in self.ops.fields.items()}

    def year(self, version: str, year: int, deck: str, mos: list[date] | None = None, bias_key: str = "") -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        rt = self.rates(deck, year)
        brent = self.mk.deck_value(deck, "BRENT", year)
        px = self.field_prices(deck, year)
        gas_adj = self.mk.deck_value(deck, "GAS_CONTRACT_ADJ", year)
        cracks = self.cfg["refinery"]["cracks_usd_bbl"]
        yields = self.cfg["refinery"]["yields"]
        for mo in mos or months(date(year, 1, 1), date(year, 12, 1)):
            nd = (month_end(mo) - mo).days + 1
            up_sold: dict[str, int] = defaultdict(int)
            plans = {fid: self.ops.plan_month(fid, mo) for fid in self.ops.fields}
            for fid, f in self.ops.fields.items():
                pm = plans[fid]
                ent = f["entity"]
                self.line(out, version, ent, mo, "400100", "USD", -cents(pm["sold_oil"] * px[fid]), rt, pc=f"PC-{fid}",
                          qty=pm["sold_oil"], unit="BBL", product="PRD-CRUDE")
                gp = self.ops.gas_price[f["gas_buyer"]] + gas_adj
                ga = "400210" if f["gas_buyer"].startswith("NEG-") else "400200"
                self.line(out, version, ent, mo, ga, "USD", -cents(pm["sold_gas_mmbtu"] * gp), rt, pc=f"PC-{fid}",
                          qty=pm["sold_gas_mmbtu"], unit="MMBTU", product="PRD-GAS")
                up_sold[ent] += pm["sold_oil"]
                fee = C.TERMINAL_FEE_USD_BBL.get(fid)
                if fee:
                    self.line(out, version, ent, mo, "510500", "USD", cents(pm["sold_oil"] * fee), rt, cc=f"CC-{ent}-OPS", pc=f"PC-{fid}")
            for ent, q in up_sold.items():
                fee = cents(q * C.MARKETING_FEE_USD_BBL)
                self.line(out, version, ent, mo, "510600", "USD", fee, rt, cc=f"CC-{ent}-ADMIN")
                self.line(out, version, "NEG-005", mo, "400600", "USD", -fee, rt, cc="CC-NEG-005-TRADE")
            om = plans["FLD-OMN-A"]
            self.line(out, version, "NEG-008", mo, "510510", "USD", cents(om["net_oil"] * 1.10), rt, cc="CC-NEG-008-OPS")
            self.line(out, version, "NEG-009", mo, "400410", "USD", -cents(om["net_oil"] * 1.10), rt, cc="CC-NEG-009-PIPE")
            self.line(out, version, "NEG-009", mo, "400400", "USD", -cents((om["gross_oil"] - om["net_oil"] + 36000 * nd) * 1.10), rt,
                      cc="CC-NEG-009-PIPE")
            ga_gas = plans["FLD-UAE-A"]["gross_gas"] + plans["FLD-UAE-B"]["gross_gas"]
            ic_gas = sum(-x["amt"] for x in out if x["version"] == version and x["year"] == mo.year and x["month"] == mo.month
                         and x["acct"] == "400210")
            self.line(out, version, "NEG-004", mo, "500300", "USD", ic_gas, rt, cc="CC-NEG-004-PLANT")
            self.line(out, version, "NEG-004", mo, "400800", "USD", -cents(ga_gas / 1000 * 30 * 0.55 * brent), rt, cc="CC-NEG-004-PLANT")
            self.line(out, version, "NEG-004", mo, "400200", "USD", -cents(ga_gas * 0.97 * HV * 0.88 * 3.40), rt, cc="CC-NEG-004-PLANT")
            part = plans["FLD-UAE-A"]["gross_gas"] - plans["FLD-UAE-A"]["net_gas"]
            self.line(out, version, "NEG-004", mo, "400400", "USD", -cents(part * HV * 0.45), rt, cc="CC-NEG-004-PLANT")
            self.line(out, version, "NEG-011", mo, "400400", "USD", -cents(plans["FLD-QAT-JV"]["gross_gas"] * HV * 0.12), rt, cc="CC-NEG-011-GASOPS")
            # Refinery and marketing.
            intake = 0
            for dd in days(mo, month_end(mo)):
                av = 1.0
                for t in self.cfg["refinery"]["turnarounds"]:
                    if t["start"] <= dd.isoformat() <= t["end"]:
                        av = t["availability"]
                intake += int(160000 * self.cfg["refinery"]["utilisation"] * av)
            rev = sum(intake * y_ * (brent + cracks[pr]) for pr, y_ in yields.items())
            self.line(out, version, "NEG-015", mo, "400300", "USD", -cents(rev * 0.6), rt, cc="CC-NEG-015-REFOPS", qty=intake, unit="BBL")
            self.line(out, version, "NEG-015", mo, "400310", "USD", -cents(rev * 0.4), rt, cc="CC-NEG-015-REFOPS")
            ic_crude = cents(450000 * px["FLD-UAE-A"])
            self.line(out, version, "NEG-015", mo, "500100", "USD", cents(intake * (brent - 0.9)) - ic_crude, rt, cc="CC-NEG-015-REFOPS")
            self.line(out, version, "NEG-015", mo, "500110", "USD", ic_crude, rt, cc="CC-NEG-015-REFOPS")
            self.line(out, version, "NEG-002", mo, "400110", "USD", -ic_crude, rt, pc="PC-FLD-UAE-A", qty=450000, unit="BBL", product="PRD-CRUDE")
            self.line(out, version, "NEG-002", mo, "400100", "USD", ic_crude, rt, pc="PC-FLD-UAE-A", qty=-450000, unit="BBL", product="PRD-CRUDE")
            self.line(out, version, "NEG-016", mo, "500200", "USD", cents(rev * 0.4), rt, cc="CC-NEG-016-SALES")
            self.line(out, version, "NEG-016", mo, "400300", "USD", -cents(rev * 0.4 * 1.025), rt, cc="CC-NEG-016-SALES")
            # Recurring costs, IC fees and services.
            for ent, lines in C.COST_LINES.items():
                for key, acct, fn, ccy, base, route, cat in lines:
                    self.line(out, version, ent, mo, acct, ccy, C.plan_c(base, mo.year, ent, key, bias_key), rt, cc=f"CC-{ent}-{fn}")
            for seller, buyer, rv, cost, ccy, base, sfn, bfn in C.IC_FEES:
                amt = cents(base * 1.03 ** (mo.year - 2026))
                self.line(out, version, seller, mo, rv, ccy, -amt, rt, cc=f"CC-{seller}-{sfn}")
                self.line(out, version, buyer, mo, cost, ccy, amt, rt, cc=f"CC-{buyer}-{bfn}")
            for seller, cust, ccy, base, fn in C.THIRD_PARTY_SERVICES:
                self.line(out, version, seller, mo, "400500", ccy, -cents(base * 1.03 ** (mo.year - 2026)), rt, cc=f"CC-{seller}-{fn}")
            # Payroll from the HR plan.
            for r in self.people.payroll_plan(year, mo).values():
                self.line(out, version, r["entity"], mo, "520100", r["ccy"], r["base_c"], rt, cc=r["cc"])
                self.line(out, version, r["entity"], mo, "520110", r["ccy"], r["allow_c"], rt, cc=r["cc"])
            # JV operator budgets at NEG's effective WI.
            for j in self.m["jv"]:
                wi = _wi(self.m, j["field"], month_end(mo))
                g = sum(b["gross_c"] for b in self.jv.budget if b["jv"] == j["id"] and b["period"] == period(mo) and b["budget_year"] == year
                        and b["version"] == 1)
                self.line(out, version, j["neg_entity"], mo, "510400", "USD", int(round(g * wi)), rt, cc=f"CC-{j['neg_entity']}-JVMGT",
                          pc=f"PC-{j['field']}")
            # DD&A and interest.
            for fid, f in self.ops.fields.items():
                pm = plans[fid]
                self.line(out, version, f["entity"], mo, "600100", "USD", cents((pm["net_oil"] + pm["net_gas"] / 6) * C.DDA_USD_BOE), rt)
            for ent, usd in C.DDA_FIXED_USD.items():
                self.line(out, version, ent, mo, "600100", "USD", cents(usd), rt)
            self.line(out, version, "NEG-012", mo, "610100", "USD", cents(C.DEBT_USD * C.INTEREST_RATE / 12), rt, cc="CC-NEG-012-TREAS")
            # Capex phasing.
            for ph in self.capex.phasing:
                if ph["period"] == period(mo):
                    a = self.capex.by_id[ph["afe"]]
                    acct = "510200" if a["expensed"] else "150200"
                    self.line(out, version, a["entity"], mo, acct, "USD", ph["current_c"], rt, wbs=a["wbs_master"],
                              pc=main_pc(a["entity"]) if not a["asset"] else f"PC-{a['asset']}")
        return out


def _wi(m: dict[str, Any], asset: str, d: date) -> float:
    from .master import wi_on
    return wi_on(m, asset, d)


def aggregate_actuals(led: Ledger, version: str, mos: set[tuple[int, int]]) -> list[dict[str, Any]]:
    """Actual months of a latest-estimate version: GL P&L and capex lines aggregated by entity/account/cc/pc/wbs/ccy."""
    agg: dict[tuple[Any, ...], list[int]] = defaultdict(lambda: [0, 0, 0])
    kinds = {a["erp"]: a["kind"] for a in led.m["account"]}
    for x in led.lines:
        if (x["year"], x["month"]) not in mos:
            continue
        if kinds[x["acct"]] != "PL" and x["acct"] != "150200":
            continue
        k = (x["entity"], x["year"], x["month"], x["acct"], x["cc"], x["pc"], x["wbs"], x["ccy"], x["lccy"])
        a = agg[k]
        a[0] += x["amt"]
        a[1] += x["usd"]
        a[2] += x["lc"]
    out = []
    for (ent, y, mth, acct, cc, pc, wbs, ccy, lccy), (amt, usd, lc) in sorted(agg.items(), key=lambda kv: str(kv[0])):
        if amt == 0 and usd == 0:
            continue
        out.append({"version": version, "entity": ent, "year": y, "month": mth, "acct": acct, "cc": cc, "pc": pc, "wbs": wbs,
                    "ccy": ccy, "amt": amt, "rate": round(usd / amt, 8) if amt else 1.0, "usd": usd, "lc": lc, "lccy": lccy,
                    "qty": None, "unit": None, "product": None})
    return out


def version_checksum(rows: list[dict[str, Any]]) -> str:
    keys = sorted((r["entity"], r["year"], r["month"], r["acct"], r["cc"] or "", r["pc"] or "", r["wbs"] or "", r["ccy"], r["amt"], r["usd"])
                  for r in rows)
    return sha256_text(stable_json(keys))


