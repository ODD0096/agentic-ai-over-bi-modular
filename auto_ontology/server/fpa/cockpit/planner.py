"""Scenario Planning's planner (owner, 19 Nov 2026: "the drivers change with the metric I plan; show the up and down
scenario; the Scenario Planning tab must look exactly like this"): a fiscal year of the P&L — net revenue, operating
costs, EBITDA and operating cash flow — for a chosen scope (segments, regions), with the drivers that move the chosen
metric set by the reader.

The year: the closed months are actuals; the open months are finance's baseline (the newest latest estimate of the
current year, or next year's newest budget). A what-if moves drivers to absolute values; each driver's effect is its
stated arithmetic over the warehouse's rows, scaled to the scope by the scope's share of the line the driver moves:

* Brent        — the measured pass-through of Brent into upstream revenue per boe × upstream volume × days × change;
* Crack spread — refinery throughput × days × change (the 3-2-1 crack is the refinery's margin per barrel);
* Gas price    — midstream throughput × days × 1,037 MMBtu per mmscf × change;
* Upstream production — upstream revenue × the % change of volume (lifting costs held);
* Cost inflation — operating cost and G&A × the % change of the index;
* Rig services index — the well-services account of the scope × the % change of the index;
* Receivable days — operating cash flow only: receivables are revenue × days / 30.

Working capital follows the cockpit's statements: receivables 45 days of revenue, inventory 20 days of cost of sales,
payables a month of costs; operating cash flow = EBITDA − the change in working capital − income tax at the year-to-date
rate on EBITDA (tax ÷ EBITDA of the closed months; the plans hold no tax), as Financial Statements shows it, and free
cash flow = operating cash flow − capex. A next year's plan is compared with this year's newest forecast (year against
year); this year's forecast with the one before it. The up and down scenarios set every driver of
the metric (receivable days aside) to the favourable or unfavourable end of its own year-on-year moves (P90 / P10 of
the % change over the last two years). Nothing is written to a plan version.
"""

from __future__ import annotations

import calendar
from datetime import date
from typing import Any, Callable

import numpy as np

Read = Callable[[str], list[dict[str, Any]]]

LINES = ["Net revenue", "Operating costs", "EBITDA", "Operating cash flow"]
METRIC_DRIVERS = {
    "EBITDA": [
        "Brent",
        "Crack spread",
        "Gas price",
        "Upstream production",
        "Cost inflation",
        "Rig services index",
    ],
    "Net revenue": ["Brent", "Crack spread", "Gas price", "Upstream production"],
    "Operating costs": ["Cost inflation", "Rig services index"],
    "Operating cash flow": [
        "Brent",
        "Crack spread",
        "Gas price",
        "Upstream production",
        "Cost inflation",
        "Receivable days",
    ],
}
MARKET = [
    "Brent",
    "Crack spread",
    "Gas price",
    "Upstream production",
    "Cost inflation",
    "Rig services index",
]
UNITS = {
    "Brent": "USD/bbl",
    "Crack spread": "USD/bbl",
    "Gas price": "USD/MMBtu",
    "Upstream production": "kboe/d",
    "Cost inflation": "index",
    "Rig services index": "index",
    "Receivable days": "days",
}
# which way is good news for revenue, EBITDA and cash flow (operating costs: the other way)
UP_IS_GOOD = {
    "Brent": True,
    "Crack spread": True,
    "Gas price": True,
    "Upstream production": True,
    "Cost inflation": False,
    "Rig services index": False,
    "Receivable days": False,
}
HOW = {
    "Brent": "pass-through × upstream volume × days × the Brent change, scaled to the scope's upstream revenue",
    "Crack spread": "refinery throughput × days × the crack change, scaled to the scope's refining revenue",
    "Gas price": "midstream throughput × days × 1,037 MMBtu per mmscf × the gas price change, scaled to the scope",
    "Upstream production": "the scope's upstream revenue × the % change of volume; lifting costs held",
    "Cost inflation": "the scope's operating cost and G&A × the % change of the index",
    "Rig services index": "the scope's well-services cost × the % change of the index",
    "Receivable days": "receivables = revenue × days / 30; cash flow falls by the change in receivables",
}
DSO, DIO = 45.0, 20.0
MMBTU_PER_MMSCF = 1037.0


def _m(v: Any) -> str:
    return str(v)[:10]


def _shift(iso: str, months: int) -> str:
    d = date.fromisoformat(iso[:10])
    n = d.year * 12 + d.month - 1 + months
    return date(n // 12, n % 12 + 1, 1).isoformat()


def _days(iso: str) -> int:
    d = date.fromisoformat(iso[:10])
    return calendar.monthrange(d.year, d.month)[1]


def _q(v: Any) -> str:
    return "'" + str(v).replace("'", "''") + "'"


def load(
    read: Read, bound: Callable[[str], str], year: int | None = None
) -> dict[str, Any]:
    """Everything the planner reads for one fiscal year (default: next year when the current one has two months or
    fewer open, else the current one)."""
    last = _m(read(bound("SELECT max(fiscal_period) AS m FROM gl_line"))[0]["m"])
    y0 = int(last[:4])
    years = [y0, y0 + 1]
    y = year if year in years else (y0 + 1 if int(last[5:7]) >= 10 else y0)
    months = [date(y, m, 1).isoformat() for m in range(1, 13)]
    vers = read(
        bound(f"""
        SELECT version_id, version_name, version_type, fiscal_year, status FROM plan_version
         WHERE fiscal_year IN ({y0}, {y0 + 1}) ORDER BY status_date DESC""")
    )
    le = [
        v
        for v in vers
        if v["version_type"] == "latest_estimate" and int(v["fiscal_year"]) == y
    ]
    bud = next(
        (
            v
            for v in vers
            if v["version_type"] == "budget" and int(v["fiscal_year"]) == y
        ),
        None,
    )
    base_v = le[0] if (y == y0 and le) else bud
    prior_v = le[1] if (y == y0 and len(le) > 1) else None
    # a next year's plan against this year's newest forecast (screen audit, 20 Nov 2026: with no prior of its own year
    # the column stayed empty and the default view read 0.00% everywhere); its months are a year earlier
    if y > y0:
        prior_v = next(
            (
                v
                for v in vers
                if v["version_type"] == "latest_estimate"
                and int(v["fiscal_year"]) == y0
            ),
            None,
        )
    ids = [v["version_id"] for v in (base_v, prior_v, bud) if v]
    lst = ", ".join(_q(i) for i in dict.fromkeys(ids)) or "''"
    grain = "e.segment, c.region_id, p.pl_line, (p.account_id = '610200') AS well"
    plan = read(
        bound(f"""
        SELECT p.version_id, p.fiscal_period AS m, {grain}, sum(p.pl_amount_usd_m)::float8 AS v
          FROM plan_line p JOIN cost_centre c USING (cost_centre_id) JOIN legal_entity e USING (entity_id)
         WHERE p.version_id IN ({lst}) AND extract(year FROM p.fiscal_period) IN ({y0}, {y}) GROUP BY 1, 2, 3, 4, 5, 6""")
    )
    # income tax at the year-to-date rate on EBITDA (the plans hold none): tax ÷ EBITDA of this year's closed months
    tx = read(
        bound(f"""
        SELECT (SELECT -sum(amount_usd_m) FROM below_ebitda WHERE pl_line = 'Income tax'
                   AND fiscal_period BETWEEN DATE '{y0}-01-01' AND DATE '{last}')::float8 AS tax,
               (SELECT sum(pl_amount_usd_m) FROM gl_line
                 WHERE fiscal_period BETWEEN DATE '{y0}-01-01' AND DATE '{last}')::float8 AS ebitda""")
    )[0]
    tax_rate = (
        float(tx["tax"]) / float(tx["ebitda"])
        if tx.get("tax") is not None and tx.get("ebitda")
        else None
    )
    # the months between the last closed month and the planned year (next year planned in November: Nov–Dec), on this
    # year's latest estimate, so the paths run on from the actuals without a gap (owner, 19 Nov 2026: "fix the gap")
    bridge_v = next(
        (
            v
            for v in vers
            if v["version_type"] == "latest_estimate" and int(v["fiscal_year"]) == y0
        ),
        None,
    )
    bridge = (
        read(
            bound(f"""
        SELECT p.fiscal_period AS m, {grain}, sum(p.pl_amount_usd_m)::float8 AS v
          FROM plan_line p JOIN cost_centre c USING (cost_centre_id) JOIN legal_entity e USING (entity_id)
         WHERE p.version_id = {_q(bridge_v["version_id"])} AND p.fiscal_period > DATE '{last}'
           AND p.fiscal_period < DATE '{months[0]}' GROUP BY 1, 2, 3, 4, 5""")
        )
        if bridge_v and y > y0
        else []
    )
    actual = read(
        bound(f"""
        SELECT p.fiscal_period AS m, {grain}, sum(p.pl_amount_usd_m)::float8 AS v
          FROM gl_line p JOIN cost_centre c USING (cost_centre_id) JOIN legal_entity e USING (entity_id)
         WHERE p.fiscal_period >= DATE '{_shift(min(last, months[0]), -12)}' AND p.fiscal_period <= DATE '{last}'
         GROUP BY 1, 2, 3, 4, 5""")
    )
    series: dict[str, dict[str, float]] = {}
    for r in read(
        bound(f"""SELECT driver_label, period_month AS m, value::float8 AS v FROM driver_series
         WHERE period_month > DATE '{_shift(last, -36)}' AND period_month <= DATE '{last}'""")
    ):
        series.setdefault(str(r["driver_label"]), {})[_m(r["m"])] = float(r["v"])
    pt = read(
        bound("""
        WITH r AS (SELECT g.fiscal_period AS m, sum(g.pl_amount_usd_m) AS rev FROM gl_line g
                     JOIN cost_centre c USING (cost_centre_id) JOIN legal_entity e USING (entity_id)
                    WHERE e.segment = 'Upstream' AND g.pl_line = 'Revenue' GROUP BY 1),
        x AS (SELECT r.m, r.rev * 1e6 / (p.value * 1000 * extract(day FROM (r.m + INTERVAL '1 month - 1 day'))) AS per_boe,
                     b.value AS brent
                FROM r JOIN driver_series p ON p.driver_label = 'Upstream production' AND p.period_month = r.m
                JOIN driver_series b ON b.driver_label = 'Brent' AND b.period_month = r.m)
        SELECT regr_slope(per_boe, brent)::float8 AS slope, regr_r2(per_boe, brent)::float8 AS r2, count(*) AS n FROM x""")
    )[0]
    regions = {
        str(r["region_id"]): str(r["region_name"])
        for r in read(bound("SELECT region_id, region_name FROM region"))
    }
    # the year's capital spend by segment (actual, latest estimate, budget) and the fields' production (plan, actual):
    # the table's Capex and Production volume rows (owner, 19 Nov 2026, the photo of the earlier build)
    capex = read(
        bound(f"""
        SELECT c.fiscal_period AS m, e.segment, sum(c.actual_usd_m)::float8 AS a,
               sum(c.latest_estimate_usd_m)::float8 AS le, sum(c.budget_usd_m)::float8 AS b
          FROM capex_monthly c JOIN legal_entity e USING (entity_id)
         WHERE extract(year FROM c.fiscal_period) = {y} GROUP BY 1, 2""")
    )
    production = read(
        bound(f"""
        SELECT p.fiscal_period AS m, s.region_id, sum(p.actual_volume)::float8 AS a, sum(p.plan_volume)::float8 AS pl
          FROM production_monthly p JOIN asset s USING (asset_id)
         WHERE s.asset_type = 'field' AND extract(year FROM p.fiscal_period) = {y} GROUP BY 1, 2""")
    )
    presets: dict[str, dict[str, Any]] = {}
    for r in read(
        bound("""SELECT preset_id, preset_name, description, driver_label, change_pct::float8 AS pct, sort_order,
                        owner_name FROM scenario_preset ORDER BY sort_order, driver_label""")
    ):
        p = presets.setdefault(
            str(r["preset_id"]),
            {
                "id": r["preset_id"],
                "name": r["preset_name"],
                "description": r["description"],
                "sort": r["sort_order"],
                "owner": r.get("owner_name"),
                "changes": {},
            },
        )
        p["changes"][str(r["driver_label"])] = float(r["pct"])
    return {
        "last_month": last,
        "year": y,
        "years": years,
        "months": months,
        "baseline_version": base_v,
        "prior_version": prior_v,
        "plan_version": bud,
        "plan": plan,
        "bridge_version": bridge_v if bridge else None,
        "bridge": bridge,
        "actual": actual,
        "volumes": series,
        "regions": regions,
        "pass_through": {"slope": pt["slope"], "r2": pt["r2"], "n": int(pt["n"] or 0)},
        "presets": sorted(presets.values(), key=lambda p: p["sort"]),
        "capex": capex,
        "production": production,
        "tax_rate": tax_rate,
    }


def drivers(ctx: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Each driver's latest value, its slider range (the history's low and high, widened by a fifth) and its
    year-on-year moves (P10 / P90 of the % change over the last two years)."""
    last = ctx["last_month"]
    out: dict[str, dict[str, Any]] = {}
    for d in MARKET:
        s = ctx["volumes"].get(d, {})
        vals = [s[k] for k in sorted(s)]
        latest = s.get(last, vals[-1] if vals else None)
        yoy = [
            s[k] / s[_shift(k, -12)] - 1
            for k in sorted(s)
            if _shift(k, -12) in s and s[_shift(k, -12)]
        ]
        lo, hi = (min(vals), max(vals)) if vals else (0.0, 0.0)
        out[d] = {
            "label": d,
            "unit": UNITS[d],
            "latest": latest,
            "min": lo - 0.2 * (hi - lo) - 0.1 * abs(lo),
            "max": hi + 0.2 * (hi - lo) + 0.1 * abs(hi),
            "p10": float(np.percentile(yoy, 10)) if yoy else -0.1,
            "p90": float(np.percentile(yoy, 90)) if yoy else 0.1,
            "how": HOW[d],
        }
    out["Receivable days"] = {
        "label": "Receivable days",
        "unit": "days",
        "latest": DSO,
        "min": 25.0,
        "max": 75.0,
        "p10": 0.0,
        "p90": 0.0,
        "how": HOW["Receivable days"],
    }
    return out


def _in_scope(r: dict[str, Any], segments: set[str], regions: set[str]) -> bool:
    return (not segments or r["segment"] in segments) and (
        not regions or str(r["region_id"]) in regions
    )


def _buckets(
    rows: list[dict[str, Any]], scope: Callable[[dict[str, Any]], bool]
) -> dict[str, dict[str, float]]:
    """Per month: revenue, cost of sales, opex + G&A, well services, all lines; total and in scope by segment."""
    out: dict[str, dict[str, float]] = {}
    for r in rows:
        m = _m(r["m"])
        b = out.setdefault(
            m,
            {
                "rev": 0.0,
                "cos": 0.0,
                "opx": 0.0,
                "well": 0.0,
                "all": 0.0,
                "up_rev_all": 0.0,
                "dn_rev_all": 0.0,
                "mid_rev_all": 0.0,
                "up_rev": 0.0,
                "dn_rev": 0.0,
                "mid_rev": 0.0,
            },
        )
        v = float(r["v"])
        rev = r["pl_line"] == "Revenue"
        if rev:
            b[
                {"Upstream": "up_rev_all", "Downstream": "dn_rev_all"}.get(
                    r["segment"], "mid_rev_all"
                )
            ] += v
        if not scope(r):
            continue
        b["all"] += v
        if rev:
            b["rev"] += v
            b[
                {"Upstream": "up_rev", "Downstream": "dn_rev"}.get(
                    r["segment"], "mid_rev"
                )
            ] += v
        elif r["pl_line"] == "Cost of sales":
            b["cos"] += v
        elif r["pl_line"] in ("Operating cost", "G&A"):
            b["opx"] += v
            if r["well"]:
                b["well"] += v
    return out


def _nwc(rev: float, cos: float, opx: float, dso: float) -> float:
    """Working capital at a month end from that month's P&L: receivables + inventory − payables (the statements' rule)."""
    return rev * dso / 30 + (-cos) * DIO / 30 - (-(cos + opx))


def evaluate(
    ctx: dict[str, Any],
    metric: str = "EBITDA",
    segments: list[str] | None = None,
    regions: list[str] | None = None,
    values: dict[str, float] | None = None,
    adjust: dict[str, float] | None = None,
) -> dict[str, Any]:
    metric = metric if metric in LINES else "EBITDA"
    seg, reg = set(segments or []), set(regions or [])
    scope = lambda r: _in_scope(r, seg, reg)  # noqa: E731
    drv = drivers(ctx)
    values = {k: float(v) for k, v in (values or {}).items() if k in drv}
    adjust = {
        k: float(v)
        for k, v in (adjust or {}).items()
        if k in ("Net revenue", "Operating costs") and v
    }
    last, months = ctx["last_month"], ctx["months"]
    open_m = [m for m in months if m > last]
    # the paths run from the month after the last actual: the bridge months (this year's latest estimate) and then the
    # planned year's open months; the year's figures count the planned year only
    bridge = _buckets(ctx.get("bridge") or [], scope)
    path_m = sorted(m for m in bridge if m > last) + open_m
    bv, pv, plv = ctx["baseline_version"], ctx["prior_version"], ctx["plan_version"]
    by_v = {
        vid: [r for r in ctx["plan"] if r["version_id"] == vid]
        for vid in {v["version_id"] for v in (bv, pv, plv) if v}
    }
    act = _buckets(ctx["actual"], scope)
    base = {
        **{m: act[m] for m in months if m <= last and m in act},
        **{
            m: b
            for m, b in _buckets(
                by_v.get(bv["version_id"], []) if bv else [], scope
            ).items()
            if m in open_m
        },
        **{m: bridge[m] for m in path_m if m in bridge},
    }
    vol, slope = ctx["volumes"], ctx["pass_through"]["slope"] or 0.0

    def ly(d: str, m: str) -> float:
        k = _shift(m, -12)
        while k > last:
            k = _shift(k, -12)
        return vol.get(d, {}).get(k, 0.0)

    def path(
        vals: dict[str, float], adj: dict[str, float]
    ) -> tuple[dict[str, dict[str, float]], dict[str, float]]:
        """The year's buckets with the drivers at ``vals`` (others at their latest), and each driver's effect on the
        metric for the year."""
        out = {m: dict(b) for m, b in base.items()}
        eff: dict[str, float] = {}
        for d, v in vals.items():
            x0 = drv[d]["latest"]
            if x0 is None or d == "Receivable days":
                continue
            e_rev = e_opx = 0.0
            for m in path_m:
                b = out.get(m)
                if b is None:
                    continue
                days = _days(m)
                dr = do = 0.0
                if d == "Brent" and b["up_rev_all"]:
                    dr = (
                        slope
                        * ly("Upstream production", m)
                        * 1000
                        * days
                        * (v - x0)
                        / 1e6
                        * b["up_rev"]
                        / b["up_rev_all"]
                    )
                elif d == "Crack spread" and b["dn_rev_all"]:
                    dr = (
                        ly("Refinery throughput", m)
                        * 1000
                        * days
                        * (v - x0)
                        / 1e6
                        * b["dn_rev"]
                        / b["dn_rev_all"]
                    )
                elif d == "Gas price" and b["mid_rev_all"]:
                    dr = (
                        ly("Midstream throughput", m)
                        * days
                        * MMBTU_PER_MMSCF
                        * (v - x0)
                        / 1e6
                        * b["mid_rev"]
                        / b["mid_rev_all"]
                    )
                elif d == "Upstream production" and x0:
                    dr = b["up_rev"] * (v / x0 - 1)
                elif d == "Cost inflation" and x0:
                    do = b["opx"] * (v / x0 - 1)
                elif d == "Rig services index" and x0:
                    do = b["well"] * (v / x0 - 1)
                b["rev"] += dr
                b["opx"] += do
                b["all"] += dr + do
                if m in open_m:  # the effect stated is the planned year's
                    e_rev += dr
                    e_opx += do
            eff[d] = {
                "Net revenue": e_rev,
                "Operating costs": -e_opx,
                "EBITDA": e_rev + e_opx,
                "Operating cash flow": (e_rev + e_opx) * (1 - rate),
            }[metric]
        for k, total in adj.items():
            per = total / max(len(open_m), 1)
            for m in open_m:
                if m in out:
                    if k == "Net revenue":
                        out[m]["rev"] += per
                        out[m]["all"] += per
                    else:
                        out[m]["opx"] -= per
                        out[m]["all"] -= per
        return out, eff

    rate = float(ctx.get("tax_rate") or 0.0)

    def lines(
        bk: dict[str, dict[str, float]], dso: float = DSO
    ) -> dict[str, dict[str, float]]:
        """Per month: the four lines; operating cash flow = EBITDA − the change in working capital − income tax at the
        year-to-date rate on EBITDA."""
        res: dict[str, dict[str, float]] = {}
        # the working capital the year opens with: the actual month before its first month where there is one (as
        # Financial Statements opens the year from last December's actual), so the two give the same cash flow
        o = act.get(_shift(min(bk), -1)) if bk else None
        prev = _nwc(o["rev"], o["cos"], o["opx"], DSO) if o else None
        for m in sorted(bk):
            b = bk[m]
            n = _nwc(b["rev"], b["cos"], b["opx"], dso if m in path_m else DSO)
            ocf = (b["all"] - (n - prev) if prev is not None else b["all"]) - rate * b[
                "all"
            ]
            prev = n
            res[m] = {
                "Net revenue": b["rev"],
                "Operating costs": -b["opx"],
                "EBITDA": b["all"],
                "Operating cash flow": ocf,
            }
        return res

    def fy(ls: dict[str, dict[str, float]]) -> dict[str, float]:
        return {k: sum(ls[m][k] for m in months if m in ls) for k in LINES}

    dso = values.get("Receivable days", DSO)
    work_b, effects = path({k: v for k, v in values.items()}, adjust)
    work = lines(work_b, dso)
    basel = lines(base)
    # the effect of receivable days on cash flow: the year's cash flow at those days against the latest
    if "Receivable days" in values and metric == "Operating cash flow":
        effects["Receivable days"] = (
            fy(work)["Operating cash flow"] - fy(lines(work_b))["Operating cash flow"]
        )

    def version_lines(v: dict[str, Any] | None) -> dict[str, float] | None:
        """A version's year at the scope; a version of an earlier year (this year's forecast beside next year's plan) is
        read on its own months, a year earlier, and set beside this year's."""
        if not v:
            return None
        shift = 12 * (int(ctx["year"]) - int(v.get("fiscal_year") or ctx["year"]))
        # its cash flow is worked out on its own months (opening from the actual before them), then set beside
        bk = {
            m: b
            for m, b in _buckets(by_v.get(v["version_id"], []), scope).items()
            if _shift(m, shift) in months
        }
        return fy({_shift(m, shift): x for m, x in lines(bk).items()}) if bk else None

    # the up and down scenarios: every driver of the metric at the favourable / unfavourable end of its yoy moves
    # (lower costs are good news for every metric, operating costs included: the same direction throughout)
    good_up = UP_IS_GOOD
    mdrv = [
        d
        for d in METRIC_DRIVERS[metric]
        if d != "Receivable days" and drv[d]["latest"] is not None
    ]
    best_v = {
        d: drv[d]["latest"] * (1 + (drv[d]["p90"] if good_up[d] else drv[d]["p10"]))
        for d in mdrv
    }
    worst_v = {
        d: drv[d]["latest"] * (1 + (drv[d]["p10"] if good_up[d] else drv[d]["p90"]))
        for d in mdrv
    }
    best = lines(path(best_v, {})[0])
    worst = lines(path(worst_v, {})[0])
    prior, plan = version_lines(pv), version_lines(plv)
    W, B = fy(work), fy(basel)
    table = [
        {
            "line": k,
            "unit": "USD m",
            "working": W[k],
            "baseline": B[k],
            "prior": prior[k] if prior else None,
            "plan": plan[k] if plan else None,
        }
        for k in LINES
    ]
    table += _volume_and_capex(ctx, seg, reg, values, drv)
    # free cash flow: the scenario reaches the cash (operating cash flow after tax − capex); capex is not moved by a
    # driver and the warehouse holds no debt, so net debt is not shown (screen audit, 20 Nov 2026)
    cap = next((r for r in table if r["line"] == "Capex"), None)
    ocf = next(r for r in table if r["line"] == "Operating cash flow")
    if cap is not None:
        table.append(
            {
                "line": "Free cash flow",
                "unit": "USD m",
                "working": ocf["working"] - cap["working"],
                "baseline": ocf["baseline"] - cap["baseline"],
                "prior": None,
                "plan": ocf["plan"] - cap["plan"]
                if ocf["plan"] is not None and cap["plan"] is not None
                else None,
                "fixed": True,
            }
        )
    # the chart: twelve months of actuals, then the paths from the month after the last actual (no gap)
    hist = lines(act)
    chart = [
        {"x": m, "series": "Actual", "value": hist[m][metric]}
        for m in sorted(hist)
        if m >= _shift(last, -11)
    ]
    join = hist.get(last, {}).get(metric)
    for name, ls in (
        ("Working forecast", work),
        ("Baseline", basel),
        ("Best case", best),
        ("Worst case", worst),
    ):
        if join is not None and (not path_m or path_m[0] == _shift(last, 1)):
            chart.append({"x": last, "series": name, "value": join})
        chart += [
            {"x": m, "series": name, "value": ls[m][metric]} for m in path_m if m in ls
        ]
    return {
        "metric": metric,
        "scope_segments": sorted(seg),
        "scope_regions": sorted(reg),
        "drivers": [
            {
                **{k: v for k, v in drv[d].items() if k not in ("p10", "p90")},
                "value": values.get(d, drv[d]["latest"]),
                "effect": effects.get(d, 0.0),
            }
            for d in METRIC_DRIVERS[metric]
        ],
        "table": table,
        "chart": chart,
        "figures": {
            "working": W[metric],
            "baseline": B[metric],
            "best": fy(best)[metric],
            "worst": fy(worst)[metric],
        },
        "up_down": {"best": best_v, "worst": worst_v},
        "adjustments": adjust,
        "tax_rate": ctx.get("tax_rate"),
    }


def compare(
    ctx: dict[str, Any],
    metric: str = "EBITDA",
    segments: list[str] | None = None,
    regions: list[str] | None = None,
) -> list[dict[str, Any]]:
    """The saved scenarios (the organisation's presets, with their owner) side by side: the year's metric, free cash
    flow where capex is in scope, and the gap to the baseline, each run through the same formulas as the planner."""
    drv = drivers(ctx)
    out = []
    for p in ctx.get("presets") or []:
        vals = {
            d: drv[d]["latest"] * (1 + pct / 100.0)
            for d, pct in (p.get("changes") or {}).items()
            if d in drv and drv[d]["latest"] is not None
        }
        vals = {d: min(max(v, drv[d]["min"]), drv[d]["max"]) for d, v in vals.items()}
        r = evaluate(ctx, metric, segments, regions, vals)
        fcf = next((t for t in r["table"] if t["line"] == "Free cash flow"), None)
        out.append(
            {
                "id": p["id"],
                "name": p["name"],
                "owner": p.get("owner"),
                "status": "What-if · not a plan version",
                "metric": metric,
                "value": r["figures"]["working"],
                "vs_baseline": r["figures"]["working"] - r["figures"]["baseline"],
                "free_cash_flow": fcf["working"] if fcf else None,
            }
        )
    return out


def _volume_and_capex(
    ctx: dict[str, Any],
    seg: set[str],
    reg: set[str],
    values: dict[str, float],
    drv: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """The table's two rows outside the P&L, for the planned year (``fixed``: not a metric to plan, no chart).

    Production volume (kboe/d, the fields; Upstream only, regions narrow it): each month's actual where it is closed,
    else its plan; the working forecast moves the open months by the Upstream production driver against its latest;
    the year is the months' average; plan = the plan's average. Capex (USD m, by segment; the data has no region):
    each month's actual, else its latest estimate, else its budget; no driver moves it; plan = the budget."""
    last, months = ctx["last_month"], ctx["months"]
    out: list[dict[str, Any]] = []
    if not seg or "Upstream" in seg:
        by: dict[str, list[float]] = {}
        for r in ctx.get("production") or []:
            if reg and str(r["region_id"]) not in reg:
                continue
            m = _m(r["m"])
            by.setdefault(m, [0.0, 0.0, 0.0])  # actual, plan, fields with an actual
            by[m][0] += r["a"] or 0.0
            by[m][1] += r["pl"] or 0.0
            by[m][2] += 1 if r["a"] is not None else 0
        if by:
            x0 = drv.get("Upstream production", {}).get("latest")
            k = values.get("Upstream production", x0) / x0 if x0 else 1.0
            base = [
                by[m][0] if (m <= last and by[m][2]) else by[m][1]
                for m in months
                if m in by
            ]
            work = [
                by[m][0] if (m <= last and by[m][2]) else by[m][1] * k
                for m in months
                if m in by
            ]
            plan = [by[m][1] for m in months if m in by]
            out.append(
                {
                    "line": "Production volume",
                    "unit": "kboe/d",
                    "working": sum(work) / len(work),
                    "baseline": sum(base) / len(base),
                    "prior": None,
                    "plan": sum(plan) / len(plan) if any(plan) else None,
                    "fixed": True,
                }
            )
    cx: dict[str, list[float]] = {}
    for r in ctx.get("capex") or []:
        if seg and r["segment"] not in seg:
            continue
        m = _m(r["m"])
        v = (
            r["a"]
            if (m <= last and r["a"] is not None)
            else (r["le"] if r["le"] is not None else r["b"])
        )
        c = cx.setdefault(m, [0.0, 0.0])
        c[0] += v or 0.0
        c[1] += r["b"] or 0.0
    if cx:
        work = sum(c[0] for c in cx.values())
        out.append(
            {
                "line": "Capex",
                "unit": "USD m",
                "working": work,
                "baseline": work,
                "prior": None,
                "plan": sum(c[1] for c in cx.values()) or None,
                "fixed": True,
            }
        )
    return out


def check(values: dict[str, float], ranges: dict[str, dict[str, Any]]) -> None:
    for k, v in values.items():
        if k not in ranges:
            raise ValueError(f"Not a driver of the planner: {k}")
        r = ranges[k]
        if not r["min"] <= float(v) <= r["max"]:
            raise ValueError(f"{k} must lie between {r['min']:.4g} and {r['max']:.4g}")
