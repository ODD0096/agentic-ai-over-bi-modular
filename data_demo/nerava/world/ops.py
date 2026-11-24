"""Operations: field production (actual and plan), wells and meters, downtime, terminal stocks and liftings,
crude/gas sales, midstream throughput, refinery throughput, yields, product stocks and sales.

Volumes are integers (BBL, MSCF, MMBTU). Daily randomness is keyed by (asset, date) so field-level
operations are identical in every profile; only the well split depends on the profile's well count.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Callable

from .. import settings
from ..util import add_months, cents, days, month_end, month_start, months, ndays, period, rhalf, rnd, rnorm, split_int
from .market import Market
from .master import wi_on

REF_MID = date(2026, 7, 1)
PLANNED_UPTIME = 0.985
HV = 1.05  # mmbtu per mscf (contract heating value)


class Ops:
    def __init__(self, p: settings.Params, m: dict[str, list[dict[str, Any]]], mk: Market):
        self.p, self.m, self.mk = p, m, mk
        cfg = settings.company()
        self.cfg = cfg
        self.fields = {f["id"]: f for f in cfg["fields"]}
        self.outages = cfg["outages"]
        self.start = p.history_start
        self.last_day = p.as_of - timedelta(days=1)  # daily facts are D-1
        self.loss_rate = cfg["oil_loss_rate"]
        self.shrink = cfg["gas_shrinkage"]
        self.gas_price = cfg["gas_prices_usd_mmbtu"]

    # ---------------------------------------------------------------- production --------------
    def cap(self, fid: str, d: date) -> tuple[float, float]:
        f = self.fields[fid]
        k = (1 - f["decline"]) ** ((d - REF_MID).days / 365.25)
        return f["oil_bpd"] * k, f["gas_mmscfd"] * 1000 * k

    def outage(self, fid: str, d: date, planned_only: bool) -> dict[str, Any] | None:
        iso = d.isoformat()
        for o in self.outages:
            if o["field"] == fid and o["start"] <= iso <= o["end"] and (o["kind"] == "P" or not planned_only):
                return o
        return None

    def avail_actual(self, fid: str, d: date) -> float:
        o = self.outage(fid, d, planned_only=False)
        if o is not None:
            return float(o["availability"])
        return max(0.95, 1 - abs(0.012 * rnorm("avail", fid, d)))

    def avail_plan(self, fid: str, d: date) -> float:
        o = self.outage(fid, d, planned_only=True)
        return (float(o["availability"]) if o else 1.0) * PLANNED_UPTIME

    def actual_day(self, fid: str, d: date) -> dict[str, Any]:
        co, cg = self.cap(fid, d)
        a = self.avail_actual(fid, d)
        oil = int(round(co * a * (1 + 0.008 * rnorm("oil", fid, d))))
        gas = int(round(cg * a * (1 + 0.010 * rnorm("gas", fid, d))))
        wc = 0.25 + 0.04 * ((d - date(2024, 1, 1)).days / 365.25) + (0.05 if fid == "FLD-OMN-A" else 0)
        wi = wi_on(self.m, fid, d)
        return {"field": fid, "date": d, "gross_oil_bbl": oil, "gross_gas_mscf": gas,
                "water_bbl": int(round(oil * wc)), "availability": round(a, 4), "wi": wi,
                "net_oil_bbl": rhalf(oil * wi), "net_gas_mscf": rhalf(gas * wi)}

    def plan_day(self, fid: str, d: date) -> dict[str, Any]:
        co, cg = self.cap(fid, d)
        a = self.avail_plan(fid, d)
        wi = wi_on(self.m, fid, d)
        oil, gas = int(round(co * a)), int(round(cg * a))
        return {"field": fid, "date": d, "plan_oil_bbl": oil, "plan_gas_mscf": gas, "wi": wi,
                "net_oil_bbl": rhalf(oil * wi), "net_gas_mscf": rhalf(gas * wi)}

    def build_production(self) -> None:
        self.field_daily = [self.actual_day(fid, d) for fid in self.fields for d in days(self.start, self.last_day)]
        self.fd = {(r["field"], r["date"]): r for r in self.field_daily}
        # Wells / meters / downtime for operated fields (historian back-allocation by weight x hours).
        wells_by_field: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for w in self.m["well"]:
            wells_by_field[w["field"]].append(w)
        self.well_daily, self.meter, self.well_downtime = [], [], []
        cum = {w["id"]: [w["cum0"], w["cum0"] * 4] for w in self.m["well"]}
        for fid, wells in wells_by_field.items():
            for d in days(self.start, self.last_day):
                fr = self.fd[(fid, d)]
                hours = []
                out = self.outage(fid, d, planned_only=False)
                for w in wells:
                    # Field-wide outages stop every well; otherwise wells run 24 h except their own trips/interventions.
                    # (Small day-to-day field availability losses are rate losses, not well downtime.)
                    h = 24.0 * (float(out["availability"]) if out else 1.0)
                    if h > 0 and rnd("wdt", w["id"], d) < 0.03:
                        h = max(0.0, h - (2 + int(rnd("wdth", w["id"], d) * 10)))
                    hours.append(round(h, 2))
                wts = [w["weight"] * h for w, h in zip(wells, hours)]
                oil = split_int(fr["gross_oil_bbl"], wts) if sum(wts) > 0 else [0] * len(wells)
                gas = split_int(fr["gross_gas_mscf"], wts) if sum(wts) > 0 else [0] * len(wells)
                for w, h, o, g in zip(wells, hours, oil, gas):
                    cum[w["id"]][0] += o
                    cum[w["id"]][1] += g
                    self.well_daily.append({"well": w["id"], "field": fid, "date": d, "hours_on": h, "oil_bbl": o,
                                            "gas_mscf": g, "water_bbl": int(round(o * 0.3))})
                    self.meter.append({"meter": w["meter"], "well": w["id"], "date": d,
                                       "cum_oil_bbl": cum[w["id"]][0], "cum_gas_mscf": cum[w["id"]][1]})
                    if h < 24.0:
                        o_ = self.outage(fid, d, planned_only=False)
                        self.well_downtime.append({"well": w["id"], "field": fid, "date": d, "hours_down": round(24 - h, 2),
                                                   "reason": (o_["cause"] if o_ else "well trip / routine intervention"),
                                                   "planned": bool(o_ and o_["kind"] == "P"),
                                                   "incident": (o_ or {}).get("incident")})
        # Field events (outages) inside the horizon.
        self.events = []
        for i, o in enumerate(self.outages, start=1):
            s, e = date.fromisoformat(o["start"]), date.fromisoformat(o["end"])
            if e < self.start or s > self.last_day:
                continue
            lost = 0
            for d in days(max(s, self.start), min(e, self.last_day)):
                co, _ = self.cap(o["field"], d)
                lost += int(round(co * (1 - o["availability"])))
            self.events.append({"event_id": f"EV-{i:04d}", "field": o["field"], "start": s, "end": e, "kind": o["kind"],
                                "cause": o["cause"], "availability": o["availability"], "deferred_gross_oil_bbl": lost,
                                "incident": o.get("incident")})

    # ---------------------------------------------------------------- liftings & sales --------
    def heel(self, fid: str, mo: date) -> int:
        return int(self.fields[fid]["parcel_bbl"] * (0.30 + 0.30 * rnd("heel", fid, mo)))

    def simulate_liftings(self, heel_override: dict[tuple[str, str], int] | None = None) -> None:
        heel_override = heel_override or {}
        self.liftings, self.stock = [], []
        for fid, f in self.fields.items():
            parcel = f["parcel_bbl"]
            stock = self.heel(fid, add_months(self.start, -1))
            for mo in months(self.start, self.last_day):
                mend = min(month_end(mo), self.last_day)
                complete = mend == month_end(mo)
                ds = list(days(mo, mend))
                prod = sum(self.fd[(fid, d)]["net_oil_bbl"] for d in ds)
                loss = sum(int(round(self.fd[(fid, d)]["net_oil_bbl"] * self.loss_rate)) for d in ds)
                heel_end = heel_override.get((fid, period(mo)), self.heel(fid, mo))
                target = stock + prod - loss - heel_end if complete else (stock + prod - loss - parcel)
                lifted, n, last = 0, 0, None
                for d in ds:
                    net = self.fd[(fid, d)]["net_oil_bbl"]
                    ls = int(round(net * self.loss_rate))
                    opening = stock
                    stock += net - ls
                    lift = 0
                    spaced = last is None or (d - last).days >= 4
                    if lifted + parcel <= target and stock - parcel >= int(0.2 * parcel) and spaced:
                        lift = parcel
                    elif complete and d == ds[-1] and target - lifted > 0:
                        lift = target - lifted
                    if lift > 0:
                        n += 1
                        last = d
                        lifted += lift
                        stock -= lift
                        self.liftings.append({"lifting_id": f"L-{f['prod_code']}-{d:%Y%m%d}-{n}", "field": fid,
                                              "bl_date": d, "qty_bbl": lift, "seq_in_month": n})
                    self.stock.append({"location": f"TERM-{f['prod_code']}", "asset": fid, "product": "PRD-CRUDE",
                                       "date": d, "opening": opening, "production_in": net, "receipts": 0,
                                       "liftings": lift, "losses": ls, "closing": stock})
                assert stock >= 0, (fid, mo, stock)

    def sold_oil(self, fid: str, mo: date) -> int:
        return sum(x["qty_bbl"] for x in self.liftings if x["field"] == fid and month_start(x["bl_date"]) == mo)

    def gas_mmbtu(self, net_mscf: int) -> int:
        return int(round(net_mscf * (1 - self.shrink) * HV))

    def build_sales(self, premium: Callable[[str, str], float]) -> None:
        """Invoice every lifting at window Brent + OSP(grade, month) + contract premium; monthly gas invoices."""
        buyers = {fid: [f"NEG-CUS-CRD{(i % 8) + 1:02d}", f"NEG-CUS-CRD{((i + 3) % 8) + 1:02d}"]
                  for i, fid in enumerate(self.fields)}
        self.sales = []
        for lf in self.liftings:
            f = self.fields[lf["field"]]
            mo = month_start(lf["bl_date"])
            if lf["field"] == "FLD-UAE-A" and lf["seq_in_month"] == 1:
                cust = "IC-NEG-015"
            else:
                cust = buyers[lf["field"]][lf["seq_in_month"] % 2]
            bench = self.mk.brent_window(lf["bl_date"])
            osp = self.mk.osp[(f["grade"], period(mo))]
            prem = premium(lf["field"], cust)
            price = round(bench + osp + prem, 4)
            amt = cents(lf["qty_bbl"] * price)
            self.sales.append({"invoice_id": f"SI-{lf['lifting_id'][2:]}", "lifting_id": lf["lifting_id"],
                               "field": lf["field"], "entity": f["entity"], "customer": cust, "product": "PRD-CRUDE",
                               "date": lf["bl_date"], "qty": lf["qty_bbl"], "unit": "BBL", "benchmark": bench,
                               "osp_diff": osp, "premium": prem, "unit_price": price, "ccy": "USD", "amount_c": amt,
                               "contract": f"CTR-S-{f['prod_code']}-{cust[-5:]}"})
        for fid, f in self.fields.items():
            for mo in months(self.start, self.last_day):
                if month_end(mo) > self.last_day:
                    continue
                net = sum(self.fd[(fid, d)]["net_gas_mscf"] for d in days(mo, month_end(mo)))
                qty = self.gas_mmbtu(net)
                buyer = f["gas_buyer"]
                price = self.gas_price[buyer]
                cust = f"IC-{buyer}" if buyer.startswith("NEG-") else buyer
                self.sales.append({"invoice_id": f"GI-{f['prod_code']}-{mo:%Y%m}", "lifting_id": None, "field": fid,
                                   "entity": f["entity"], "customer": cust, "product": "PRD-GAS", "date": month_end(mo),
                                   "qty": qty, "unit": "MMBTU", "benchmark": price, "osp_diff": 0.0, "premium": 0.0,
                                   "unit_price": price, "ccy": "USD", "amount_c": cents(qty * price),
                                   "contract": f"CTR-G-{f['prod_code']}"})

    # ---------------------------------------------------------------- midstream ----------------
    def build_midstream(self) -> None:
        self.facility_daily, self.nominations, self.mid_sales = [], [], []
        for d in days(self.start, self.last_day):
            inlet = self.fd[("FLD-UAE-A", d)]["gross_gas_mscf"] + self.fd[("FLD-UAE-B", d)]["gross_gas_mscf"]
            av = 1.0 if rnd("gpav", d) > 0.02 else 0.8
            self.facility_daily.append({"facility": "FAC-GP-AE", "date": d, "throughput": inlet, "unit": "MSCF",
                                        "availability": av, "ngl_bbl": int(round(inlet / 1000 * 30)),
                                        "residue_mmbtu": int(round(inlet * (1 - self.shrink) * HV * 0.88))})
            shp = {"IC-NEG-008": self.fd[("FLD-OMN-A", d)]["net_oil_bbl"],
                   "NEG-CUS-SHP01": self.fd[("FLD-OMN-A", d)]["gross_oil_bbl"] - self.fd[("FLD-OMN-A", d)]["net_oil_bbl"],
                   "NEG-CUS-SHP02": int(22000 * (1 + 0.05 * rnorm("shp2", d))),
                   "NEG-CUS-SHP03": int(14000 * (1 + 0.05 * rnorm("shp3", d)))}
            self.facility_daily.append({"facility": "FAC-PL-OM", "date": d, "throughput": sum(shp.values()), "unit": "BBL",
                                        "availability": 1.0 if rnd("plav", d) > 0.01 else 0.9, "ngl_bbl": 0,
                                        "residue_mmbtu": 0, "by_shipper": shp})
        for mo in months(self.start, self.last_day):
            if month_end(mo) > self.last_day:
                continue
            ds = list(days(mo, month_end(mo)))
            dset = set(ds)
            pl = [r for r in self.facility_daily if r["facility"] == "FAC-PL-OM" and r["date"] in dset]
            for sh in ("IC-NEG-008", "NEG-CUS-SHP01", "NEG-CUS-SHP02", "NEG-CUS-SHP03"):
                act = sum(r["by_shipper"][sh] for r in pl)
                nom = int(round(act * (1 + 0.03 * rnorm("nom", sh, mo)), -3))
                self.nominations.append({"facility": "FAC-PL-OM", "period": period(mo), "shipper": sh,
                                         "nominated_bbl": nom, "actual_bbl": act})
                self.mid_sales.append({"invoice_id": f"TI-OM-{mo:%Y%m}-{sh[-3:]}", "entity": "NEG-009", "customer": sh,
                                       "kind": "tariff", "date": month_end(mo), "qty": act, "unit": "BBL",
                                       "unit_price": 1.10, "ccy": "USD", "amount_c": cents(act * 1.10),
                                       "product": "PRD-CRUDE", "contract": f"CTR-T-OM-{sh[-3:]}"})
            gp = [r for r in self.facility_daily if r["facility"] == "FAC-GP-AE" and r["date"] in dset]
            ngl = sum(r["ngl_bbl"] for r in gp)
            res = sum(r["residue_mmbtu"] for r in gp)
            ngl_px = round(0.55 * self.mk.brent_month_avg(mo), 4)
            self.mid_sales.append({"invoice_id": f"NI-AE-{mo:%Y%m}", "entity": "NEG-004", "customer": "CUS-NGL-01",
                                   "kind": "ngl", "date": month_end(mo), "qty": ngl, "unit": "BBL", "unit_price": ngl_px,
                                   "ccy": "USD", "amount_c": cents(ngl * ngl_px), "product": "PRD-NGL", "contract": "CTR-NGL-AE"})
            self.mid_sales.append({"invoice_id": f"RG-AE-{mo:%Y%m}", "entity": "NEG-004", "customer": "CUS-GAS-RES",
                                   "kind": "gas", "date": month_end(mo), "qty": res, "unit": "MMBTU", "unit_price": 3.40,
                                   "ccy": "USD", "amount_c": cents(res * 3.40), "product": "PRD-GAS", "contract": "CTR-RG-AE"})
            part = sum(self.fd[("FLD-UAE-A", d)]["gross_gas_mscf"] - self.fd[("FLD-UAE-A", d)]["net_gas_mscf"] for d in ds)
            tq = int(round(part * HV))
            self.mid_sales.append({"invoice_id": f"TL-AE-{mo:%Y%m}", "entity": "NEG-004", "customer": "NEG-CUS-SHP01",
                                   "kind": "tolling", "date": month_end(mo), "qty": tq, "unit": "MMBTU", "unit_price": 0.45,
                                   "ccy": "USD", "amount_c": cents(tq * 0.45), "product": "PRD-GAS", "contract": "CTR-TL-AE"})
            qg = sum(self.fd[("FLD-QAT-JV", d)]["gross_gas_mscf"] for d in ds)
            qq = int(round(qg * HV))
            self.mid_sales.append({"invoice_id": f"TL-QA-{mo:%Y%m}", "entity": "NEG-011", "customer": "CUS-QA-TOLL",
                                   "kind": "tolling", "date": month_end(mo), "qty": qq, "unit": "MMBTU", "unit_price": 0.12,
                                   "ccy": "USD", "amount_c": cents(qq * 0.12), "product": "PRD-GAS", "contract": "CTR-TL-QA"})

    # ---------------------------------------------------------------- refinery -----------------
    def build_refinery(self) -> None:
        ref = self.cfg["refinery"]
        tas = ref["turnarounds"]
        yields = ref["yields"]
        products = list(yields)
        self.refinery_daily, self.yields, self.crude_receipts, self.product_sales = [], [], [], []
        ic_parcels = [s for s in self.sales if s["customer"] == "IC-NEG-015"]
        ic_arrivals = {s["date"] + timedelta(days=18): s for s in ic_parcels}
        tank = 1_800_000
        pstock = {pr: 250_000 for pr in products}
        k = 0
        for d in days(self.start, self.last_day):
            av = 1.0
            for t in tas:
                if t["start"] <= d.isoformat() <= t["end"]:
                    av = t["availability"]
            intake = int(round(160000 * ref["utilisation"] * av * (1 + 0.02 * rnorm("ref", d))))
            intake = min(intake, tank)
            opening = tank
            rec = 0
            if d in ic_arrivals:
                s = ic_arrivals[d]
                rec += s["qty"]
                self.crude_receipts.append({"receipt_id": f"RC-{s['lifting_id'][2:]}", "date": d, "qty_bbl": s["qty"],
                                            "source": "IC", "seller": "NEG-002", "bl_date": s["date"], "price": s["unit_price"],
                                            "amount_c": s["amount_c"], "invoice_ref": s["invoice_id"]})
            if tank - intake + rec < 1_400_000:
                k += 1
                q = 700_000
                bl = d - timedelta(days=12)
                px = round(self.mk.brent_window(bl) - 0.90, 4)
                rec += q
                self.crude_receipts.append({"receipt_id": f"RC-3P-{d:%Y%m%d}-{k}", "date": d, "qty_bbl": q, "source": "3P",
                                            "seller": f"NEG-SUP-CRD{(k % 3) + 1:02d}", "bl_date": bl, "price": px,
                                            "amount_c": cents(q * px), "invoice_ref": f"PI-{d:%Y%m%d}-{k}"})
            loss = int(round(intake * 0.0005))
            tank = tank + rec - intake - loss
            outs = split_int(int(round(intake * sum(yields.values()))), [yields[pr] for pr in products])
            self.refinery_daily.append({"date": d, "crude_intake_bbl": intake, "utilisation": round(intake / 160000, 4),
                                        "availability": av, "tank_opening": opening, "tank_receipts": rec,
                                        "tank_losses": loss, "tank_closing": tank,
                                        "fuel_and_loss_bbl": intake - sum(outs)})
            for pr, q in zip(products, outs):
                self.yields.append({"date": d, "product": pr, "output_bbl": q,
                                    "yield_pct": round(q / intake, 5) if intake else 0.0})
        # Product stocks with month-end liftings (lift-to-heel).
        self.product_stock = []
        by_day = defaultdict(dict)
        for y in self.yields:
            by_day[y["date"]][y["product"]] = y["output_bbl"]
        for mo in months(self.start, self.last_day):
            mend = min(month_end(mo), self.last_day)
            for pr in products:
                for d in days(mo, mend):
                    out = by_day[d][pr]
                    loss = int(round(out * 0.0004))
                    opening = pstock[pr]
                    pstock[pr] += out - loss
                    lift = 0
                    if d == month_end(mo):
                        heel = int(200_000 * (0.8 + 0.4 * rnd("pheel", pr, mo)))
                        lift = max(0, pstock[pr] - heel)
                        pstock[pr] -= lift
                        if lift:
                            px = round(self.mk.product_month_avg(pr, mo), 4)
                            ic = int(round(lift * 0.4))
                            third = split_int(lift - ic, [1, 1, 1])
                            parts = [("IC-NEG-016", ic)] + [(f"NEG-CUS-PRD{i + 1:02d}", q) for i, q in enumerate(third)]
                            for cust, q in parts:
                                self.product_sales.append({"invoice_id": f"PS-{pr[4:8]}-{mo:%Y%m}-{cust[-3:]}",
                                                           "entity": "NEG-015", "customer": cust, "product": pr,
                                                           "date": d, "qty": q, "unit": "BBL", "unit_price": px, "ccy": "USD",
                                                           "amount_c": cents(q * px), "contract": f"CTR-P-{pr[4:8]}"})
                            mk_px = round(px * 1.025, 4)
                            q16 = split_int(ic, [1, 1, 1])
                            for i, q in enumerate(q16):
                                self.product_sales.append({"invoice_id": f"PM-{pr[4:8]}-{mo:%Y%m}-{i + 4}",
                                                           "entity": "NEG-016", "customer": f"NEG-CUS-PRD{i + 4:02d}",
                                                           "product": pr, "date": d, "qty": q, "unit": "BBL",
                                                           "unit_price": mk_px, "ccy": "USD", "amount_c": cents(q * mk_px),
                                                           "contract": f"CTR-M-{pr[4:8]}"})
                    self.product_stock.append({"location": "TANK-NL1-" + pr[4:], "asset": "FAC-REF-NL", "product": pr,
                                               "date": d, "opening": opening, "production_in": out, "receipts": 0,
                                               "liftings": lift, "losses": loss, "closing": pstock[pr]})

    # ---------------------------------------------------------------- plan ---------------------
    def plan_month(self, fid: str, mo: date) -> dict[str, int]:
        oil = gas = net_oil = net_gas = 0
        for d in days(mo, month_end(mo)):
            r = self.plan_day(fid, d)
            oil += r["plan_oil_bbl"]
            gas += r["plan_gas_mscf"]
            net_oil += r["net_oil_bbl"]
            net_gas += r["net_gas_mscf"]
        loss = int(round(net_oil * self.loss_rate))
        return {"gross_oil": oil, "gross_gas": gas, "net_oil": net_oil, "net_gas": net_gas,
                "sold_oil": net_oil - loss, "sold_gas_mmbtu": self.gas_mmbtu(net_gas), "days": ndays(mo)}
