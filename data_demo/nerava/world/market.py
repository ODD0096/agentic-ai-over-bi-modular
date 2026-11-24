"""Synthetic market data: Brent and product quotes, FX, OSP differentials, CPI, rate curves, price decks.

Monthly anchors are fictional; daily values are anchor + smooth wave + hashed noise, so every value is
deterministic for a seed. Pegged currencies (AED, OMR, QAR) are fixed at their peg.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

from .. import settings
from ..util import days, is_weekday, months, period, rnorm, rnd

MKT_START = date(2023, 12, 1)

# Fictional monthly Brent anchors (USD/bbl).
BRENT = {
    2023: [0] * 11 + [78.0],
    2024: [80.5, 82.0, 84.5, 87.0, 83.0, 82.0, 84.0, 79.0, 74.5, 75.5, 74.0, 73.0],
    2025: [77.0, 75.0, 72.0, 67.5, 64.5, 69.5, 70.0, 67.0, 68.0, 64.5, 63.5, 62.5],
    2026: [70.0, 71.0, 72.0, 73.0, 74.0, 75.0, 76.5, 80.5, 83.0, 80.6, 78.2, 78.0],
}
# Fictional EUR and GBP anchors (USD per unit).
EUR = {
    2023: [0] * 11 + [1.09],
    2024: [1.09, 1.08, 1.09, 1.07, 1.08, 1.07, 1.08, 1.10, 1.11, 1.09, 1.06, 1.05],
    2025: [1.04, 1.04, 1.08, 1.12, 1.13, 1.15, 1.16, 1.16, 1.17, 1.16, 1.15, 1.16],
    2026: [1.12, 1.11, 1.12, 1.13, 1.14, 1.14, 1.15, 1.15, 1.16, 1.17, 1.17, 1.17],
}
GBP = {
    2023: [0] * 11 + [1.27],
    2024: [1.27, 1.26, 1.27, 1.25, 1.27, 1.27, 1.28, 1.30, 1.33, 1.31, 1.27, 1.26],
    2025: [1.24, 1.25, 1.29, 1.32, 1.33, 1.36, 1.35, 1.34, 1.35, 1.33, 1.32, 1.33],
    2026: [1.30, 1.30, 1.31, 1.32, 1.33, 1.34, 1.34, 1.35, 1.36, 1.37, 1.37, 1.37],
}
# Mean OSP differentials vs Brent per grade (USD/bbl).
OSP_MEAN = {"ALPHA-BLEND": 0.80, "BRAVO-OFFSHORE": 0.40, "OMAN-C": -0.70, "QJV-CONDENSATE": -1.40, "UJV-LIGHT": 1.10}
CPI_BASE = {"AE": 100.0, "OM": 100.0, "QA": 100.0, "GB": 100.0, "NL": 100.0}
CPI_RATE = {"AE": 0.022, "OM": 0.018, "QA": 0.024, "GB": 0.034, "NL": 0.027}
TENORS = ["1M", "3M", "6M", "1Y", "2Y", "5Y", "10Y"]


class Market:
    def __init__(self, p: settings.Params):
        self.p = p
        cfg = settings.company()
        self.peg = {c["id"]: 1.0 / c["peg_units_per_usd"] for c in cfg["currencies"] if c.get("pegged_to")}
        self.peg["USD"] = 1.0
        end = p.as_of
        self.brent: dict[date, float] = {}
        self.gas_index: dict[date, float] = {}
        self.fx: dict[tuple[str, date], float] = {}
        self.product: dict[tuple[str, date], float] = {}
        cracks = cfg["refinery"]["cracks_usd_bbl"]
        for d in days(MKT_START, end):
            if not is_weekday(d):
                continue
            a = BRENT[d.year][d.month - 1]
            wave = 1.4 * math.sin(d.toordinal() / 9.0) + 0.6 * math.sin(d.toordinal() / 3.3)
            self.brent[d] = round(a + wave + 0.55 * rnorm("brent", d), 2)
            self.gas_index[d] = round(3.1 + 0.25 * math.sin(d.toordinal() / 40) + 0.08 * rnorm("gasidx", d), 3)
            for ccy, anchors in (("EUR", EUR), ("GBP", GBP)):
                av = anchors[d.year][d.month - 1]
                self.fx[(ccy, d)] = round(av + 0.004 * math.sin(d.toordinal() / 7.0) + 0.002 * rnorm("fx", ccy, d), 6)
            for ccy in ("AED", "OMR", "QAR"):
                self.fx[(ccy, d)] = round(self.peg[ccy], 8)
            for prod, crack in cracks.items():
                self.product[(prod, d)] = round(self.brent[d] + crack + 1.2 * math.sin(d.toordinal() / 17.0)
                                                + 0.4 * rnorm("crack", prod, d), 2)
        self.trading_days = sorted(self.brent)
        self.osp: dict[tuple[str, str], float] = {}
        for mo in months(MKT_START, end):
            for g, mu in OSP_MEAN.items():
                self.osp[(g, period(mo))] = round(mu + 0.25 * rnorm("osp", g, mo), 2)
        self.cpi: dict[tuple[str, str], float] = {}
        for c, base in CPI_BASE.items():
            for mo in months(MKT_START, end):
                t = (mo.year - 2024) + (mo.month - 1) / 12
                self.cpi[(c, period(mo))] = round(base * (1 + CPI_RATE[c]) ** t * (1 + 0.0015 * rnorm("cpi", c, mo)), 2)
        self.curves: dict[tuple[str, str], float] = {}
        for mo in months(MKT_START, end):
            short = 5.3 - 0.06 * max(0, (mo.year - 2024) * 12 + mo.month - 7)
            short = max(3.4, short)
            for i, t in enumerate(TENORS):
                self.curves[(period(mo), t)] = round(short + 0.08 * i - 0.02 * i * i + 0.03 * rnorm("crv", mo, t), 4)
        self.decks = build_decks(p)

    # -- lookups ---------------------------------------------------------------------------------
    def fx_rate(self, ccy: str, d: date) -> float:
        """USD per unit of ccy on d: the same day, or the latest published day up to 3 days before."""
        if ccy == "USD":
            return 1.0
        for back in range(0, 4):
            r = self.fx.get((ccy, d - timedelta(days=back)))
            if r is not None:
                return r
        raise KeyError(f"no {ccy} rate within 3 days before {d}")

    def brent_window(self, d: date) -> float:
        """Pricing window: mean of 5 trading days centred on the B/L date (2 before, on/next, 2 after)."""
        idx = next(i for i, x in enumerate(self.trading_days) if x >= d)
        win = self.trading_days[max(0, idx - 2): idx + 3]
        return round(sum(self.brent[x] for x in win) / len(win), 4)

    def brent_month_avg(self, mo: date) -> float:
        vals = [v for d, v in self.brent.items() if d.year == mo.year and d.month == mo.month]
        return round(sum(vals) / len(vals), 4)

    def product_month_avg(self, prod: str, mo: date) -> float:
        vals = [v for (pr, d), v in self.product.items() if pr == prod and d.year == mo.year and d.month == mo.month]
        return round(sum(vals) / len(vals), 4)

    def deck(self, deck_id: str, version: int | None = None) -> dict[str, Any]:
        cands = [d for d in self.decks if d["deck_id"] == deck_id and (version is None or d["version"] == version)]
        return sorted(cands, key=lambda d: d["version"])[-1]

    def deck_value(self, deck_id: str, series: str, per: str | int) -> float:
        dk = self.deck(deck_id)
        key = str(per)
        for pt in dk["points"]:
            if pt["series"] == series and pt["period"] == key:
                return float(pt["value"])
        year = key[:4]
        for pt in dk["points"]:
            if pt["series"] == series and pt["period"] == year:
                return float(pt["value"])
        raise KeyError(f"{deck_id}/{series}/{per}")


def _deck(deck_id: str, version: int, scenario: str, status: str, purpose: str, approved_at: str | None,
          effective_from: str, as_of: str, years: list[int], brent: float, eur: float, gbp: float,
          gas_adj: float = 0.0, osp_shift: float = 0.0, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    pts = []
    for y in years:
        pts.append({"series": "BRENT", "period": str(y), "value": brent, "unit": "USD/BBL"})
        pts.append({"series": "FX_EURUSD", "period": str(y), "value": eur, "unit": "USD/EUR"})
        pts.append({"series": "FX_GBPUSD", "period": str(y), "value": gbp, "unit": "USD/GBP"})
        for c, units in (("AED", 3.6725), ("OMR", 0.3845), ("QAR", 3.64)):
            pts.append({"series": f"FX_{c}USD", "period": str(y), "value": round(1 / units, 8), "unit": f"USD/{c}"})
        for g, mu in OSP_MEAN.items():
            pts.append({"series": f"OSP_{g}", "period": str(y), "value": round(mu + osp_shift, 2), "unit": "USD/BBL"})
        pts.append({"series": "GAS_CONTRACT_ADJ", "period": str(y), "value": gas_adj, "unit": "USD/MMBTU"})
    d = {"deck_id": deck_id, "version": version, "scenario": scenario, "status": status, "purpose": purpose,
         "approved_at": approved_at, "approved_by_persona": "PER-CFO" if approved_at else None,
         "effective_from": effective_from, "as_of": as_of, "points": pts, "label": "SYNTHETIC DEMO"}
    if extra:
        d.update(extra)
    return d


def build_decks(p: settings.Params) -> list[dict[str, Any]]:
    decks = [
        _deck("BUD24", 1, "BASE", "approved", "budget 2024", "2023-10-20", "2024-01-01", "2023-10-10", [2024], 80.0, 1.08, 1.25),
        _deck("BUD25", 1, "BASE", "approved", "budget 2025", "2024-10-18", "2025-01-01", "2024-10-08", [2025], 78.0, 1.08, 1.27),
        _deck("BUD26", 1, "BASE", "approved", "budget 2026", "2025-10-21", "2026-01-01", "2025-10-09", [2026], 77.0, 1.04, 1.21),
        _deck("LE26Q2", 1, "BASE", "approved", "latest estimate 2026 (Q2)", "2026-06-12", "2026-06-12", "2026-06-05", [2026], 75.0, 1.14, 1.33),
        _deck("LE26Q3", 1, "BASE", "approved", "latest estimate 2026 (Q3)", "2026-09-14", "2026-09-14", "2026-09-08", [2026], 79.0, 1.16, 1.36),
        # 2027 planning decks (fixture B): v1 superseded, v2 current. Low/high re-confirmed in v2.
        _deck("PD27-BASE", 1, "BASE", "superseded", "planning 2027", "2026-07-03", "2026-07-01", "2026-06-26", [2027], 78.0, 1.15, 1.34),
        _deck("PD27-LOW", 1, "LOW", "superseded", "planning 2027", "2026-07-03", "2026-07-01", "2026-06-26", [2027], 65.0, 1.15, 1.34, osp_shift=-0.3),
        _deck("PD27-HIGH", 1, "HIGH", "superseded", "planning 2027", "2026-07-03", "2026-07-01", "2026-06-26", [2027], 90.0, 1.15, 1.34, osp_shift=0.2),
        _deck("PD27-BASE", 2, "BASE", "approved", "planning 2027", "2026-10-16", "2026-10-15", "2026-10-09", [2027], 80.0, 1.16, 1.36),
        _deck("PD27-LOW", 2, "LOW", "approved", "planning 2027", "2026-10-16", "2026-10-15", "2026-10-09", [2027], 65.0, 1.16, 1.36, osp_shift=-0.3),
        _deck("PD27-HIGH", 2, "HIGH", "approved", "planning 2027", "2026-10-16", "2026-10-15", "2026-10-09", [2027], 90.0, 1.16, 1.36, osp_shift=0.2),
    ]
    if p.prof.get("strategic_years"):
        decks.append(_deck("STRAT28", 1, "BASE", "working", "strategic plan 2028-2030 (working)", None, "2026-11-01",
                           "2026-10-30", list(p.prof["strategic_years"]), 75.0, 1.15, 1.34))
    return decks


def realised_adjustments(mk: Market) -> list[dict[str, Any]]:
    return [{"grade": g, "period": per, "osp_diff_usd_bbl": v} for (g, per), v in sorted(mk.osp.items())]


def jitter(*keys: Any) -> float:
    return rnd(*keys)
