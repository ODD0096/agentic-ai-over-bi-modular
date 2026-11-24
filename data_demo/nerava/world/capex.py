"""AFE / capex projects: baseline, change orders, phasing, actual spend, EAC versions, milestones,
carryover candidates and (separately) approved carryover allocations.

All AFE budgets are in USD. Actual spend is posted through purchase-order goods receipts (or, for the JV
compression project, through the operator's JIB capital lines) so it reconciles to the GL by WBS.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from .. import settings
from ..util import add_months, cents, month_end, months, period, pick, rint, rnd, rnorm, split_int

TYPES = [("DRILLING", 0.30), ("WELL_INTERVENTION", 0.12), ("PIPELINE", 0.10), ("REFINING", 0.10),
         ("SUSTAINING", 0.22), ("EXPANSION", 0.10), ("EXPLORATION", 0.06)]
TYPE_ENTITIES = {"DRILLING": ["NEG-002", "NEG-003", "NEG-008"], "WELL_INTERVENTION": ["NEG-002", "NEG-003", "NEG-008"],
                 "PIPELINE": ["NEG-004", "NEG-009"], "REFINING": ["NEG-015"],
                 "SUSTAINING": ["NEG-002", "NEG-003", "NEG-004", "NEG-008", "NEG-009", "NEG-011", "NEG-015", "NEG-016"],
                 "EXPANSION": ["NEG-002", "NEG-004", "NEG-008", "NEG-015"], "EXPLORATION": ["NEG-007"]}
TYPE_SIZE = {"DRILLING": (4e6, 28e6), "WELL_INTERVENTION": (0.6e6, 4e6), "PIPELINE": (5e6, 45e6), "REFINING": (3e6, 40e6),
             "SUSTAINING": (0.8e6, 9e6), "EXPANSION": (15e6, 80e6), "EXPLORATION": (6e6, 22e6)}
TYPE_SUP = {"DRILLING": "DRILL", "WELL_INTERVENTION": "WELLSVC", "PIPELINE": "EPC", "REFINING": "EPC",
            "SUSTAINING": "MAINT", "EXPANSION": "EPC", "EXPLORATION": "DRILL"}
ENTITY_ASSET = {"NEG-002": "FLD-UAE-A", "NEG-003": "FLD-UAE-B", "NEG-008": "FLD-OMN-A", "NEG-004": "FAC-GP-AE",
                "NEG-009": "FAC-PL-OM", "NEG-015": "FAC-REF-NL", "NEG-016": "FAC-REF-NL", "NEG-011": None, "NEG-007": None,
                "NEG-010": "FLD-QAT-JV"}
CUTOFF = date(2026, 10, 1)  # last month with posted actuals (Oct 2026)

CARRYOVER_RULES = [
    {"rule_id": "CR-1", "text": "AFE is approved and not closed or cancelled"},
    {"rule_id": "CR-2", "text": "physical progress (actual / EAC) is at least 10%"},
    {"rule_id": "CR-3", "text": "projected 2026 underspend (2026 phasing - 2026 actual - Nov-Dec forecast) is at least USD 0.5m"},
    {"rule_id": "CR-4", "text": "capital AFE (expensed AFEs cannot carry over)"},
]


def _wtype(*keys: Any) -> str:
    u = rnd(*keys)
    acc = 0.0
    for t, w in TYPES:
        acc += w
        if u < acc:
            return t
    return TYPES[-1][0]


def s_curve(n: int) -> list[float]:
    return [1.0 + 2.0 * (1 - abs((i + 0.5) / n - 0.5) * 2) for i in range(n)]


def doa_approver(usd: float) -> str:
    return "PER-BU-HEAD" if usd <= 2e6 else ("PER-CFO" if usd <= 25e6 else "BOARD")


class Capex:
    def __init__(self, p: settings.Params):
        self.p = p
        self.afes: list[dict[str, Any]] = []
        n = int(p.prof["afe_count"])
        fixtures = self._fixture_specs()
        for i in range(1, n - len(fixtures) + 1):
            t = _wtype("afetype", i)
            ent = pick(TYPE_ENTITIES[t], "afeent", i)
            lo, hi = TYPE_SIZE[t]
            base = round(lo + (hi - lo) * rnd("afesize", i) ** 1.6, -4)
            start = add_months(date(2024, 1, 1), rint(0, 35, "afestart", i))  # approved by the as-of date
            dur = rint(3, 20, "afedur", i) if t not in ("WELL_INTERVENTION", "SUSTAINING") else rint(2, 8, "afedur", i)
            self.afes.append(self._afe(i, t, ent, base, start, dur, factor=0.86 + 0.3 * rnd("afef", i)))
        for k, spec in enumerate(fixtures, start=n - len(fixtures) + 1):
            self.afes.append(self._afe(k, **spec))
        self._derive()

    @staticmethod
    def _fixture_specs() -> list[dict[str, Any]]:
        return [
            # Fixture A: expensed intervention after the FLD-UAE-B shutdown; amount is set by the calibration.
            {"t": "WELL_INTERVENTION", "ent": "NEG-003", "base": 0.0, "start": date(2026, 10, 1), "dur": 1, "factor": 1.0,
             "key": "FX-INT-UAEB", "expensed": True, "title": "UAE-B gas-lift compressor and riser intervention (INC-2026-UAEB-01)"},
            # JV compression (non-operated, billed through JIB capital lines); overrun risk with rising EAC.
            {"t": "EXPANSION", "ent": "NEG-010", "base": 74.0e6, "start": date(2025, 5, 1), "dur": 26, "factor": 1.12,
             "key": "FX-QJV-CMP", "jv": "JV-QAT", "title": "QAT-JV gas compression project (non-operated, NEG share)"},
            # High consumption drilling campaign (>= 90% consumed).
            {"t": "DRILLING", "ent": "NEG-002", "base": 26.0e6, "start": date(2026, 1, 1), "dur": 12, "factor": 1.05,
             "key": "FX-UAEA-DRL", "title": "UAE-A infill drilling campaign 2026"},
            # Carryover candidate: slow 2026 progress.
            {"t": "PIPELINE", "ent": "NEG-009", "base": 32.0e6, "start": date(2026, 2, 1), "dur": 16, "factor": 1.0,
             "key": "FX-OMPL-DBN", "slow2026": 0.55, "title": "Oman trunkline debottlenecking"},
            {"t": "REFINING", "ent": "NEG-015", "base": 18.0e6, "start": date(2026, 4, 1), "dur": 3, "factor": 0.97,
             "key": "FX-REF-FCC", "title": "Refinery NL-1 FCC turnaround capital scope"},
        ]

    def _afe(self, i: int, t: str, ent: str, base: float, start: date, dur: int, factor: float, key: str | None = None,
             expensed: bool = False, title: str | None = None, jv: str | None = None, slow2026: float | None = None) -> dict[str, Any]:
        yy = start.year % 100
        afe = {"id": f"NEG-AFE-{i:04d}", "native": f"AFE-{yy:02d}-{i:04d}", "project": f"P-{yy:02d}-{i:04d}",
               "wbs": f"W-{yy:02d}-{i:04d}-01", "wbs_master": f"NEG-WBS-{i:04d}-01", "type": t, "entity": ent,
               "asset": ENTITY_ASSET.get(ent), "baseline_usd": base, "start": start, "dur": dur,
               "end": month_end(add_months(start, dur - 1)), "factor": factor, "fixture_key": key, "expensed": expensed,
               "title": title or f"{t.replace('_', ' ').title()} project {i:04d} (DEMO)", "jv": jv, "slow2026": slow2026,
               "supplier_cat": TYPE_SUP[t], "approved_on": add_months(start, -1).replace(day=12 + i % 10)}
        return afe

    def set_amount(self, key: str, base: float, fixed_spend_c: int | None = None) -> None:
        for a in self.afes:
            if a["fixture_key"] == key:
                a["baseline_usd"] = base
                a["fixed_spend_c"] = fixed_spend_c
        self._derive()

    def by_key(self, key: str) -> dict[str, Any]:
        return next(a for a in self.afes if a["fixture_key"] == key)

    def _derive(self) -> None:
        """Change orders, phasing, actual spend (to Oct 2026), forecast and EAC versions per AFE."""
        self.changes, self.phasing, self.spend, self.eac, self.milestones = [], [], [], [], []
        self.by_id = {a["id"]: a for a in self.afes}
        for a in self.afes:
            i = a["id"]
            base_c = cents(a["baseline_usd"])
            chg = []
            for k in range(rint(0, 3, "nchg", i)) if a["fixture_key"] is None else range(1 if a["fixture_key"] in ("FX-QJV-CMP",) else 0):
                pct = 0.04 + 0.12 * rnd("chgp", i, k)
                when = add_months(a["start"], 1 + int(rnd("chgm", i, k) * max(1, a["dur"] - 1)))
                st = "approved" if rnd("chgs", i, k) > 0.25 else ("pending" if when > date(2026, 9, 1) else "rejected")
                if a["fixture_key"] == "FX-QJV-CMP":
                    pct, when, st = 0.08, date(2026, 3, 18), "approved"
                if when > self.p.as_of:
                    continue
                chg.append({"change_id": f"CO-{a['native'][4:]}-{k + 1}", "afe": i, "amount_c": cents(a["baseline_usd"] * pct),
                            "status": st, "requested_on": when, "decided_on": when.replace(day=min(28, when.day + 5)) if st != "pending" else None,
                            "approver_persona": doa_approver(a["baseline_usd"] * pct) if st == "approved" else None,
                            "reason": pick(["scope growth", "market rate escalation", "design change", "schedule recovery"], "chgr", i, k)})
            self.changes.extend(chg)
            approved_c = base_c + sum(c["amount_c"] for c in chg if c["status"] == "approved")
            a["approved_c"] = approved_c
            ms = months(a["start"], a["end"])
            w = s_curve(len(ms))
            plan = split_int(approved_c, w)
            base_plan = split_int(base_c, w)
            for mo, pc, bc in zip(ms, plan, base_plan):
                self.phasing.append({"afe": i, "period": period(mo), "baseline_c": bc, "current_c": pc})
            total_act = 0
            a_spend = []
            for mo, pc in zip(ms, plan):
                f = a["factor"]
                if a["slow2026"] and mo.year == 2026:
                    f = a["slow2026"]
                amt = cents(pc / 100 * f * (1 + 0.08 * rnorm("spend", i, mo))) if pc else 0
                kind = "actual" if mo <= CUTOFF else "forecast"
                a_spend.append({"afe": i, "period": period(mo), "month": mo, "amount_c": max(0, amt), "kind": kind})
                if kind == "actual":
                    total_act += max(0, amt)
            if a.get("fixed_spend_c") is not None:  # fixture A: actual = the calibrated intervention receipt
                a_spend = [{"afe": i, "period": period(ms[0]), "month": ms[0], "amount_c": a["fixed_spend_c"], "kind": "actual"}]
                total_act = a["fixed_spend_c"]
            if a["slow2026"]:  # re-phase the 2026 shortfall into 2027 (forecast)
                short = sum(p_["current_c"] for p_ in self.phasing if p_["afe"] == i and p_["period"].startswith("2026")) - \
                        sum(s["amount_c"] for s in a_spend if s["period"].startswith("2026"))
                extra = split_int(max(0, short), [1, 1, 1, 1])
                for k, mo in enumerate(months(add_months(a["end"], 1), add_months(a["end"], 4))):
                    a_spend.append({"afe": i, "period": period(mo), "month": mo, "amount_c": extra[k], "kind": "forecast"})
            self.spend.extend(a_spend)
            a["actual_to_date_c"] = total_act
            a["final_c"] = sum(s["amount_c"] for s in a_spend)
            status = "closed" if a["end"] < date(2026, 6, 1) else ("completed" if a["end"] < self.p.as_of else
                                                                     ("in_progress" if a["start"] <= self.p.as_of else "approved"))
            a["status"] = status
            # EAC versions: monthly from start to Oct 2026, converging from the approved budget to the final cost.
            ems = [mo for mo in ms if mo <= CUTOFF]
            for k, mo in enumerate(ems):
                prog = (k + 1) / len(ms)
                act = sum(s["amount_c"] for s in a_spend if s["kind"] == "actual" and s["month"] <= mo)
                est_total = int(approved_c + (a["final_c"] - approved_c) * min(1.0, prog * 1.4))
                self.eac.append({"afe": i, "version_date": month_end(mo), "version": k + 1, "actual_to_date_c": act,
                                 "eac_c": max(est_total, act), "etc_c": max(est_total, act) - act,
                                 "basis": "monthly cost report (synthetic)"})
            for k, (mname, frac) in enumerate([("FID / AFE approval", 0.0), ("contract award", 0.15),
                                                ("mechanical completion", 0.85), ("handover / commissioning", 1.0)]):
                pd_ = add_months(a["start"], int(round(frac * (a["dur"] - 1))))
                pd_ = pd_ if k else a["approved_on"]
                actual_d = pd_ if pd_ <= CUTOFF and status != "approved" else None
                self.milestones.append({"afe": i, "milestone": mname, "seq": k + 1, "planned_date": pd_, "actual_date": actual_d})

    def carryover(self, commitments_c: dict[str, int]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """2026 unspent candidates (rules CR-1..CR-4) and, separately, approved 2027 allocations (inert history)."""
        cands, allocs = [], []
        for a in self.afes:
            ph26 = sum(p_["current_c"] for p_ in self.phasing if p_["afe"] == a["id"] and p_["period"].startswith("2026"))
            if ph26 <= 0:
                continue
            act26 = sum(s["amount_c"] for s in self.spend if s["afe"] == a["id"] and s["kind"] == "actual" and s["period"].startswith("2026"))
            fc26 = sum(s["amount_c"] for s in self.spend if s["afe"] == a["id"] and s["kind"] == "forecast" and s["period"].startswith("2026"))
            under = ph26 - act26 - fc26
            last_eac = [e for e in self.eac if e["afe"] == a["id"]]
            prog = (a["actual_to_date_c"] / last_eac[-1]["eac_c"]) if last_eac and last_eac[-1]["eac_c"] else 0.0
            rules = {"CR-1": a["status"] in ("approved", "in_progress"), "CR-2": prog >= 0.10, "CR-3": under >= 50_000_000,
                     "CR-4": not a["expensed"]}
            if under <= 0:
                continue
            eligible = all(rules.values())
            cands.append({"candidate_id": f"CO27-{a['native'][4:]}", "afe": a["id"], "phasing_2026_c": ph26, "actual_2026_c": act26,
                          "forecast_nov_dec_c": fc26, "underspend_c": under, "open_commitment_c": commitments_c.get(a["id"], 0),
                          "progress": round(prog, 4), "rules": rules, "eligible": eligible})
            if eligible and (a["fixture_key"] is not None or rnd("alloc", a["id"]) < 0.65):
                share = 0.8 + 0.2 * rnd("allocs", a["id"])
                allocs.append({"allocation_id": f"CA27-{a['native'][4:]}", "candidate_id": f"CO27-{a['native'][4:]}", "afe": a["id"],
                               "approved_c": int(under * share), "status": "approved", "approved_on": date(2026, 11, 10),
                               "approver_persona": doa_approver(under / 100 * share), "budget_version": "BUD-2027-WRK"})
        return cands, allocs
