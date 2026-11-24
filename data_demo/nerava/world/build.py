"""Build the whole NEG world for a profile, including the deterministic calibration of fixture A.

Fixture A calibration (FINANCIAL_LOGIC.md §11-12). Targets are met by solving for five natural records,
never by storing bridge numbers:
  1. budget plug   - NEG-002 'G&A professional fees' central allocation budget line, Oct 2026 (BUD-2026)
  2. volume        - FLD-OMN-A end-of-October terminal heel (one lifting larger/smaller)
  3. price         - October OSP differential of the ALPHA-BLEND grade (FLD-UAE-A cargoes)
  4. FX            - GBP subsea repair receipt at NEG-003 (fixed USD 1.21/GBP budget vs dated actual rate)
  5. lifting/interv- USD intervention receipt on the fixture AFE (UAE-B gas-lift/riser intervention)
  6. other         - AED incident-response receipt at NEG-003
The decomposition is then recomputed from the canonical tables by analytics/bridge SQL and tested.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .. import settings
from ..analytics.bridge import TARGETS, TOLERANCE_USD, decompose
from ..util import cents, month_end, months, period, rnd, set_seed, split_int
from . import finance as F
from .capex import Capex
from .jv import JV
from .market import Market
from .master import build as build_master
from .ops import Ops
from .people import People
from .procurement import Procurement

OCT = date(2026, 10, 1)
CAPEX_ENVELOPE_2027 = {"NEG-002": 620e6, "NEG-003": 480e6, "NEG-007": 90e6, "NEG-008": 260e6, "NEG-004": 120e6, "NEG-009": 70e6,
                       "NEG-015": 210e6, "NEG-016": 30e6, "NEG-006": 40e6}
SELLER_ACCT = {"PRD-CRUDE": ("400100", "400110"), "PRD-GAS": ("400200", "400210"), "PRD-NGL": ("400800", "400800"),
               "tariff": ("400400", "400410"), "tolling": ("400400", "400410")}
BUYER_ACCT = {"PRD-CRUDE": "500110", "PRD-GAS": "500300", "tariff": "510510"}
for _p in ("PRD-GASOLINE", "PRD-DIESEL", "PRD-JET", "PRD-FUELOIL", "PRD-NAPHTHA"):
    SELLER_ACCT[_p] = ("400300", "400310")
    BUYER_ACCT[_p] = "500200"


class World:
    def __init__(self, p: settings.Params, verbose: bool = False):
        set_seed(p.seed)
        self.p, self.verbose = p, verbose
        self.m = build_master(p)
        self.mk = Market(p)
        self.ops = Ops(p, self.m, self.mk)
        self.ops.build_production()
        self.people = People(p, self.m)
        self.capex = Capex(p)
        self.jv = JV(p, self.m, self.ops, self.capex)
        self.planner = F.Planner(p, self.m, self.mk, self.ops, self.people, self.jv, self.capex)
        self.line_of = {a["erp"]: a["mgmt_line"] for a in self.m["account"]}
        self.bridge_of = {x["id"]: (x["bridge"] if x["ebitda"] else None) for x in self.m["mgmt_line"]}
        self.line_of.update({"699999": "UNMAPPED"})
        self.calibration: dict[str, Any] = {}
        self.plans: dict[str, list[dict[str, Any]]] = {}
        y0 = p.history_start.year
        for y in range(y0, 2027):
            self.plans[f"BUD-{y}"] = self.planner.year(f"BUD-{y}", y, f"BUD{y % 100}", bias_key="B")
        self._volume_and_price()
        self.ops.build_midstream()
        self.ops.build_refinery()
        self.proc = Procurement(p, self.m)
        self.proc.build_opex()
        self.proc.build_direct()
        self.proc.build_terminal_fees(self.ops.liftings, {fid: f["entity"] for fid, f in self.ops.fields.items()})
        self.proc.build_capex(self.capex)
        self._ledger()
        self._calibrate_costs()
        F.post_payments(self.led, self.proc.invoices)
        F.post_receipts(self.led, self.ops.sales + self.ops.mid_sales + self.ops.product_sales)
        F.post_ic_settlements(self.led)
        F.post_dividends(self.led)
        self._other_versions()

    # ---------------------------------------------------------------- helpers -----------------
    def log(self, *a: Any) -> None:
        if self.verbose:
            print(*a)

    def budget_rates(self, deck: str = "BUD26", year: int = 2026) -> dict[str, float]:
        return self.planner.rates(deck, year)

    def oct_budget(self) -> list[dict[str, Any]]:
        return [x for x in self.plans["BUD-2026"] if x["month"] == 10 and x["entity"] in F.UPSTREAM]

    def oct_actual(self) -> list[dict[str, Any]]:
        return [x for x in self.led.lines if x["year"] == 2026 and x["month"] == 10 and x["entity"] in F.UPSTREAM]

    def components(self) -> dict[str, float]:
        return decompose(self.oct_actual(), self.oct_budget(), self.budget_rates(), self.line_of, self.bridge_of)

    def _budget_rev(self) -> dict[tuple[str, str], tuple[float, float]]:
        out: dict[tuple[str, str], list[float]] = {}
        for x in self.oct_budget():
            if self.line_of[x["acct"]] in ("REV_OIL", "REV_GAS"):
                g = out.setdefault((x["pc"], x["product"]), [0.0, 0.0])
                g[0] += x["qty"] or 0
                g[1] += -x["usd"] / 100
        return {k: (v[0], v[1] / v[0]) for k, v in out.items()}

    # ---------------------------------------------------------------- volume & price ----------
    def _actual_qty(self) -> dict[tuple[str, str], float]:
        q: dict[tuple[str, str], float] = {}
        for fid in self.ops.fields:
            q[(f"PC-{fid}", "PRD-CRUDE")] = self.ops.sold_oil(fid, OCT)
            net = sum(self.ops.fd[(fid, d)]["net_gas_mscf"] for d in months_days(OCT))
            q[(f"PC-{fid}", "PRD-GAS")] = self.ops.gas_mmbtu(net)
        return q

    def _volume_effect(self) -> float:
        b = self._budget_rev()
        a = self._actual_qty()
        return sum((a.get(k, 0) - qb) * pb for k, (qb, pb) in b.items())

    def _premium(self, fid: str, cust: str) -> float:
        return 0.0 if cust.startswith("IC-") else round(0.30 * (rnd("prem", fid, cust) - 0.5), 2)

    def _volume_and_price(self) -> None:
        if not (self.p.history_start <= OCT):
            raise SystemExit("every profile must include October 2026")
        self.ops.simulate_liftings()
        ve0 = self._volume_effect()
        pb = self._budget_rev()[("PC-FLD-OMN-A", "PRD-CRUDE")][1]
        delta = round((TARGETS["volume"] - ve0) / pb)
        heel0 = self.ops.heel("FLD-OMN-A", OCT)
        if heel0 - delta < 0:
            raise SystemExit(f"volume calibration infeasible: heel {heel0} delta {delta}")
        override = {("FLD-OMN-A", "2026-10"): heel0 - delta}
        self.ops.simulate_liftings(override)
        ve = self._volume_effect()
        self.calibration["volume"] = {"record": "FLD-OMN-A terminal heel at 2026-10-31", "base_heel_bbl": heel0,
                                      "calibrated_heel_bbl": heel0 - delta, "extra_lifted_bbl": delta, "effect_usd": ve}
        self.log("volume effect", ve0, "->", ve, "delta bbl", delta)
        # Price: solve the ALPHA-BLEND October OSP differential.
        self.ops.build_sales(self._premium)
        b = self._budget_rev()
        def price_effect() -> tuple[float, float]:
            pe, qa = 0.0, 0.0
            for s in self.ops.sales:
                if s["date"].year == 2026 and s["date"].month == 10 and s["entity"] in F.UPSTREAM:
                    k = (f"PC-{s['field']}", s["product"])
                    pe += s["amount_c"] / 100 - b[k][1] * s["qty"]
                    if k == ("PC-FLD-UAE-A", "PRD-CRUDE"):
                        qa += s["qty"]
            return pe, qa
        pe0, qa = price_effect()
        key = ("ALPHA-BLEND", "2026-10")
        osp0 = self.mk.osp[key]
        self.mk.osp[key] = round(osp0 + (TARGETS["price"] - pe0) / qa, 4)
        self.ops.build_sales(self._premium)
        pe, _ = price_effect()
        self.calibration["price"] = {"record": "OSP ALPHA-BLEND 2026-10 (SRC-MKT realised price adjustment)", "base_osp": osp0,
                                     "calibrated_osp": self.mk.osp[key], "effect_usd": pe}
        self.log("price effect", pe0, "->", pe)

    # ---------------------------------------------------------------- ledger ------------------
    def _ledger(self) -> None:
        led = self.led = F.Ledger(self.p, self.m, self.mk)
        F.post_opening(led, self.p, self.capex)
        F.post_sales(led, self.ops.sales, SELLER_ACCT, BUYER_ACCT)
        F.post_sales(led, self.ops.mid_sales, SELLER_ACCT, BUYER_ACCT)
        F.post_sales(led, self.ops.product_sales, SELLER_ACCT, BUYER_ACCT)
        F.post_crude_purchases(led, self.ops.crude_receipts)
        F.post_procurement(led, self.proc)
        self.payroll: dict[str, dict[str, dict[str, Any]]] = {}
        for mo in months(self.p.history_start, self.p.as_of):
            self.payroll[period(mo)] = F.post_payroll(led, self.people, mo)
            F.post_ic_fees(led, mo)
            F.post_marketing_fees(led, self.ops.sales, mo)
            F.post_dda_interest(led, self.ops, mo)
        F.post_jv(led, self.jv, self.capex)
        self.suspense_vendor = F.post_suspense(led)

    def _post_new(self, grs: list[dict[str, Any]]) -> None:
        class _Sub:
            pass
        sub = _Sub()
        sub.grs = grs  # type: ignore[attr-defined]
        ids = {g["gr_id"] for g in grs}
        sub.invoices = [i for i in self.proc.invoices if i["gr_id"] in ids]  # type: ignore[attr-defined]
        F.post_procurement(self.led, sub)

    def _calibrate_costs(self) -> None:
        br = self.budget_rates()
        c0 = self.components()
        self.log("pre-calibration", {k: round(v / 1e6, 3) for k, v in c0.items()})
        # 1. budget plug (AED) so that budget EBITDA = 468.000m exactly.
        plug_usd_c = cents(c0["budget_ebitda"] - TARGETS["budget_ebitda"])
        if plug_usd_c <= 0:
            raise SystemExit(f"budget plug must be a positive cost, got {plug_usd_c / 100}")
        aed = solve_cents(plug_usd_c, br["AED"])
        self.planner.line(self.plans["BUD-2026"], "BUD-2026", "NEG-002", OCT, "530200", "AED", aed, br, cc="CC-NEG-002-ADMIN")
        self.plans["BUD-2026"][-1]["note"] = "central G&A allocation (budget)"
        self.calibration["budget_plug"] = {"record": "BUD-2026 NEG-002 530200 CC-NEG-002-ADMIN 2026-10 central allocation",
                                           "amount_aed_c": aed, "amount_usd_c": plug_usd_c}
        # 2. FX: GBP subsea repair receipt.
        c1 = self.components()
        d_fx = date(2026, 10, 22)
        r = self.mk.fx_rate("GBP", d_fx)
        need = c1["fx"] - TARGETS["fx"]  # positive USD amount of FX loss still to create
        g = int(round(need / (r - br["GBP"]) * 100))
        best = min(range(g - 3, g + 4), key=lambda x: abs(need - (cents(x / 100 * r) - cents(x / 100 * br["GBP"])) / 100))
        if best <= 0:
            raise SystemExit(f"FX calibration infeasible ({need})")
        k_fx = self.proc.knob("NEG-003", "SUBSEA", "510300", "CC-NEG-003-MAINT", "GBP", best, d_fx,
                              "Subsea riser repair after INC-2026-UAEB-01")
        self._post_new([k_fx["gr"]])
        # 3. lifting / intervention: USD intervention on the fixture AFE.
        c2 = self.components()
        k_li = cents(c2["lift_interv"] - TARGETS["lift_interv"])
        if k_li <= 0:
            raise SystemExit(f"intervention calibration infeasible ({k_li / 100})")
        afe = self.capex.by_key("FX-INT-UAEB")
        approved = round(k_li / 100 * 1.12, -5)
        self.capex.set_amount("FX-INT-UAEB", approved, fixed_spend_c=k_li)
        afe = self.capex.by_key("FX-INT-UAEB")
        n_before = len(self.proc.grs)
        self.proc.build_capex(self.capex, only=afe["id"])
        self._post_new(self.proc.grs[n_before:])
        # 4. other: AED incident response.
        c3 = self.components()
        k_ot = cents(c3["other"] - TARGETS["other"])
        if k_ot <= 0:
            raise SystemExit(f"other calibration infeasible ({k_ot / 100})")
        aed_ot = solve_cents(k_ot, br["AED"])
        k_o = self.proc.knob("NEG-003", "ENVIRO", "530600", "CC-NEG-003-HSE", "AED", aed_ot, date(2026, 10, 18),
                             "Incident response and environmental monitoring INC-2026-UAEB-01")
        self._post_new([k_o["gr"]])
        c = self.components()
        self.calibration.update({
            "fx": {"record": f"GBP subsea repair receipt {k_fx['gr']['gr_id']}", "amount_gbp_c": best, "rate_actual": r,
                   "rate_budget": br["GBP"]},
            "lift_interv": {"record": f"intervention receipt on {afe['native']}", "amount_usd_c": k_li, "afe_approved_usd": approved},
            "other": {"record": f"incident response receipt {k_o['gr']['gr_id']}", "amount_aed_c": aed_ot, "amount_usd_c": k_ot},
            "result": c})
        self.log("post-calibration", {k: round(v / 1e6, 4) for k, v in c.items()})
        for k, t in TARGETS.items():
            if abs(c[k] - t) > TOLERANCE_USD:
                raise SystemExit(f"fixture A calibration failed on {k}: {c[k]} vs {t}")
        self.knob_grs = [k_fx["gr"]["gr_id"], k_o["gr"]["gr_id"]] + [g["gr_id"] for g in self.proc.grs[n_before:n_before + 1]]

    # ---------------------------------------------------------------- versions -----------------
    def _other_versions(self) -> None:
        les = [("LE1-2026", date(2026, 2, 1), "LE26Q2", "superseded"), ("LE2-2026", date(2026, 5, 1), "LE26Q2", "approved"),
               ("LE3-2026", date(2026, 8, 1), "LE26Q3", "approved"), ("LE4-2026-WRK", date(2026, 10, 1), "LE26Q3", "working")]
        self.le_meta = []
        for vid, cut, deck, status in les:
            if cut < self.p.history_start:
                continue
            act = F.aggregate_actuals(self.led, vid, {(m_.year, m_.month) for m_ in months(date(2026, 1, 1), cut)})
            fc = self.planner.year(vid, 2026, deck, mos=[m_ for m_ in months(date(2026, 1, 1), date(2026, 12, 1)) if m_ > cut],
                                   bias_key=vid)
            self.plans[vid] = act + fc
            self.le_meta.append({"version": vid, "cutover": period(cut), "deck": deck, "status": status})
        self.plans["BUD-2027-WRK"] = self.planner.year("BUD-2027-WRK", 2027, "PD27-BASE", bias_key="W")
        # 2027 capital programme not yet covered by approved AFEs (candidates for new AFEs): an unapproved envelope per
        # entity, phased evenly; it has no WBS until an AFE is approved and is treated as deferrable in scenarios.
        rt = self.planner.rates("PD27-BASE", 2027)
        for ent, usd in CAPEX_ENVELOPE_2027.items():
            for mo, part in zip(months(date(2027, 1, 1), date(2027, 12, 1)), split_int(cents(usd), [1.0] * 12)):
                self.planner.line(self.plans["BUD-2027-WRK"], "BUD-2027-WRK", ent, mo, "150200", "USD", part, rt)
                self.plans["BUD-2027-WRK"][-1]["note"] = "unapproved 2027 capital envelope (no AFE yet)"
        for y in self.p.prof.get("strategic_years") or []:
            self.plans.setdefault("STRAT-2028-2030-WRK", []).extend(self.planner.year("STRAT-2028-2030-WRK", y, "STRAT28", bias_key="S"))


def months_days(mo: date) -> list[date]:
    return [mo + timedelta(days=i) for i in range((month_end(mo) - mo).days + 1)]


def solve_cents(usd_c: int, rate: float) -> int:
    """Transaction cents x such that cents(x * rate) == usd_c exactly (rate < 1 makes this always solvable)."""
    x = int(round(usd_c / rate))
    for d in sorted(range(-6, 7), key=abs):
        if cents((x + d) / 100 * rate) == usd_c:
            return x + d
    raise ValueError("no exact solution")
