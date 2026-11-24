"""Synthetic positions, headcount history and payroll aggregates. No personal identifiers are generated:
a position is an ID, a grade, a cost centre and an FTE; payroll is published only as cost-centre aggregates.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any

from .. import settings
from ..util import cents, months, period, pick, rnd, rnorm, split_int

ENTITY_POSITIONS = {"NEG-001": 60, "NEG-002": 520, "NEG-003": 430, "NEG-004": 210, "NEG-005": 60, "NEG-006": 330,
                    "NEG-007": 70, "NEG-008": 380, "NEG-009": 90, "NEG-010": 25, "NEG-011": 45, "NEG-012": 15,
                    "NEG-013": 230, "NEG-014": 110, "NEG-015": 360, "NEG-016": 65}
GRADES = [f"G{i:02d}" for i in range(1, 13)]
GRADE_W = [6, 12, 16, 16, 14, 11, 9, 7, 4, 3, 1.5, 0.5]
GRADE_USD = [2600, 3600, 4800, 6200, 7800, 9600, 12000, 15000, 19000, 24000, 32000, 45000]
# Fixed HR cost basis: local salary scales are set in local currency (units per USD).
COST_BASIS = {"USD": 1.0, "AED": 3.6725, "OMR": 0.3845, "QAR": 3.64, "GBP": 0.77, "EUR": 0.89}
ALLOWANCE = 0.35
FAMILIES = {"OPS": "Operations", "MAINT": "Maintenance", "WELLS": "Well engineering", "HSE": "HSE", "ADMIN": "Administration",
            "JVMGT": "Commercial", "MARINE": "Marine", "PLANT": "Operations", "PIPE": "Operations", "TRADE": "Commercial",
            "FIN": "Finance", "IT": "IT", "HR": "HR", "PROC": "Procurement", "LEGAL": "Legal", "EXPL": "Geoscience",
            "GASOPS": "Operations", "TREAS": "Finance", "SERV": "Field services", "PROJ": "Projects",
            "REFOPS": "Operations", "REFMAINT": "Maintenance", "SALES": "Commercial", "LOGIST": "Logistics",
            "EXEC": "Executive", "BOARD": "Governance"}
PAYROLL_START = date(2024, 1, 1)


class People:
    def __init__(self, p: settings.Params, m: dict[str, list[dict[str, Any]]]):
        self.p, self.m = p, m
        ent = {e["id"]: e for e in m["entity"]}
        ccs_by_ent: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for c in m["cost_centre"]:
            ccs_by_ent[c["entity"]].append(c)
        total = int(p.prof["positions"])
        counts = split_int(total, [ENTITY_POSITIONS[e] for e in ENTITY_POSITIONS])
        self.positions: list[dict[str, Any]] = []
        n = 0
        for (eid, _), cnt in zip(ENTITY_POSITIONS.items(), counts):
            ccs = ccs_by_ent[eid]
            for j in range(cnt):
                n += 1
                cc = ccs[j % len(ccs)] if j < len(ccs) else pick(ccs, "poscc", n)
                g = GRADES[_wpick(GRADE_W, "grade", n)]
                created = PAYROLL_START if rnd("newpos", n) > 0.06 else date(2024 + int(rnd("cy", n) * 3), 1 + int(rnd("cm", n) * 12), 1)
                self.positions.append({"id": f"NEG-POS-{n:06d}", "hr": f"HRP-{100000 + n * 3}", "entity": eid,
                                       "cc": cc["id"], "cc_hr": cc["hr"], "grade": g, "family": FAMILIES.get(cc["fn"], "Operations"),
                                       "fte": 1.0 if rnd("fte", n) > 0.06 else (0.5 if rnd("fte2", n) > 0.5 else 0.8),
                                       "ccy": ent[eid]["ccy"], "created": created, "persona": None})
        # Persona reference positions (reference data only).
        def senior(eid: str, fn: str | None = None) -> dict[str, Any]:
            cands = [x for x in self.positions if x["entity"] == eid and (fn is None or x["cc"].endswith("-" + fn))]
            return max(cands, key=lambda x: (x["grade"], x["id"]))
        senior("NEG-001", "EXEC")["persona"] = "PER-CFO"
        fin6 = sorted([x for x in self.positions if x["cc"] == "CC-NEG-006-FIN"], key=lambda x: x["id"])
        fin6[0]["persona"], fin6[1]["persona"], fin6[2]["persona"], fin6[3]["persona"] = (
            "PER-FPA-MGR", "PER-FPA-ANL", "PER-FPA-ANL", "PER-FIN-CTRL")
        senior("NEG-006", "IT")["persona"] = "PER-PLAT-ADM"
        senior("NEG-001", "FIN")["persona"] = "PER-INT-AUD"
        self.cc_owner = {}
        for c in m["cost_centre"]:
            cands = [x for x in self.positions if x["cc"] == c["id"] and x["persona"] is None]
            if cands:
                o = max(cands, key=lambda x: (x["grade"], x["id"]))
                o["persona"] = "PER-BUD-OWN"
                self.cc_owner[c["id"]] = o["id"]
        self.bu_head = {}
        for bu in m["business_unit"]:
            ents = [e["id"] for e in m["entity"] if e["bu"] == bu["id"]]
            cands = [x for x in self.positions if x["entity"] in ents and x["persona"] is None]
            h = max(cands, key=lambda x: (x["grade"], x["id"]))
            h["persona"] = "PER-BU-HEAD"
            self.bu_head[bu["id"]] = h["id"]
        self._simulate()

    def _simulate(self) -> None:
        """Monthly incumbency per position: leavers ~0.6%/month, vacancies last 1-4 months."""
        self.filled: dict[tuple[str, str], bool] = {}
        self.moves: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])  # (cc, period) -> [hires, leavers]
        for pos in self.positions:
            state = rnd("init", pos["id"]) > 0.05
            vac_left = 0
            for mo in months(PAYROLL_START, self.p.as_of):
                per = period(mo)
                if mo < pos["created"]:
                    continue
                if mo == pos["created"] and pos["created"] > PAYROLL_START:
                    state, vac_left = False, 1 + int(rnd("vacn", pos["id"]) * 3)
                if state and pos["persona"] is None and rnd("leave", pos["id"], mo) < 0.006:
                    state, vac_left = False, 1 + int(rnd("vac", pos["id"], mo) * 4)
                    self.moves[(pos["cc"], per)][1] += 1
                elif not state:
                    if vac_left <= 0:
                        state = True
                        self.moves[(pos["cc"], per)][0] += 1
                    else:
                        vac_left -= 1
                self.filled[(pos["id"], per)] = state

    def monthly_cost_lc(self, pos: dict[str, Any], year: int) -> float:
        usd = GRADE_USD[GRADES.index(pos["grade"])]
        return usd * COST_BASIS[pos["ccy"]] * (1.03 ** (year - 2026)) * pos["fte"]

    def payroll_actual(self, mo: date) -> dict[str, dict[str, Any]]:
        """Actual payroll per cost centre for a month (local currency cents): base + allowances (+ March bonus)."""
        per = period(mo)
        out: dict[str, dict[str, Any]] = {}
        for pos in self.positions:
            if not self.filled.get((pos["id"], per)):
                continue
            base = self.monthly_cost_lc(pos, mo.year)
            r = out.setdefault(pos["cc"], {"cc": pos["cc"], "entity": pos["entity"], "ccy": pos["ccy"], "base": 0.0, "allow": 0.0, "hc": 0, "fte": 0.0})
            r["base"] += base * (2.0 if mo.month == 3 else 1.0)
            r["allow"] += base * ALLOWANCE
            r["hc"] += 1
            r["fte"] += pos["fte"]
        for cc, r in out.items():
            k = 1 + 0.012 * rnorm("ot", cc, mo)
            r["base_c"] = cents(r["base"] * k)
            r["allow_c"] = cents(r["allow"])
            r["fte"] = round(r["fte"], 2)
        return out

    def payroll_plan(self, year: int, mo: date) -> dict[str, dict[str, Any]]:
        """Plan payroll per cost centre: every position budgeted at 96% fill rate, at the year's cost scale."""
        out: dict[str, dict[str, Any]] = {}
        for pos in self.positions:
            if pos["created"] > date(year, 1, 1) and pos["created"].year >= year:
                continue
            base = self.monthly_cost_lc(pos, year) * 0.96
            r = out.setdefault(pos["cc"], {"cc": pos["cc"], "entity": pos["entity"], "ccy": pos["ccy"], "base": 0.0, "allow": 0.0, "fte": 0.0})
            r["base"] += base * (2.0 if mo.month == 3 else 1.0)
            r["allow"] += base * ALLOWANCE
            r["fte"] += pos["fte"] * 0.96
        for r in out.values():
            r["base_c"], r["allow_c"], r["fte"] = cents(r["base"]), cents(r["allow"]), round(r["fte"], 2)
        return out


def _wpick(weights: list[float], *keys: Any) -> int:
    u = rnd(*keys) * sum(weights)
    acc = 0.0
    for i, w in enumerate(weights):
        acc += w
        if u < acc:
            return i
    return len(weights) - 1
