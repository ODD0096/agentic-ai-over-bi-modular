"""Scenario Planning's driver bridge (owner, 19 Nov 2026: "improve the model; add what-ifs"): what the next twelve months
of Group EBITDA do when the market or operating drivers move, on top of finance's own plan path.

The baseline is finance's path for the next twelve months: the newest latest estimate for the open months of this
year, the newest budget of next year for the months after it. A what-if moves drivers by a % of their latest month, and
each move is turned into EBITDA by its own stated arithmetic over the warehouse's rows:

* Brent        — the measured pass-through of Brent into upstream revenue per boe (the slope of upstream revenue per
                 boe on Brent over the months both exist, with its fit) × upstream volume × days × the price change;
* Crack spread — the 3-2-1 crack is the refinery's gross margin per barrel: refinery throughput × days × the change;
* Gas price    — midstream throughput × days × 1,037 MMBtu per million cubic feet × the change;
* Upstream production — upstream revenue of the plan path × the % change (lifting costs held);
* Cost inflation — the plan path's operating cost and G&A × the % change.

Volumes for the coming months are the same month a year earlier (the series' own seasonality). A what-if is a planning
tool, not a forecast: it is never written to a plan version, and every figure is a row or arithmetic on rows.
"""

from __future__ import annotations

import calendar
from datetime import date
from typing import Any, Callable

Read = Callable[[str], list[dict[str, Any]]]

DRIVERS = [
    "Brent",
    "Crack spread",
    "Gas price",
    "Upstream production",
    "Cost inflation",
]
UNITS = {
    "Brent": "USD/bbl",
    "Crack spread": "USD/bbl",
    "Gas price": "USD/MMBtu",
    "Upstream production": "kboe/d",
    "Cost inflation": "index",
}
MMBTU_PER_MMSCF = 1037.0
LIMIT_PCT = 50.0
HOW = {
    "Brent": "pass-through × upstream volume (kboe/d) × days × the Brent change",
    "Crack spread": "refinery throughput (kbbl/d) × days × the crack change (the crack is the margin per barrel)",
    "Gas price": "midstream throughput (mmscf/d) × days × 1,037 MMBtu per mmscf × the gas price change",
    "Upstream production": "upstream revenue of the plan path × the % change; lifting costs held",
    "Cost inflation": "operating cost and G&A of the plan path × the % change",
}


def _m(v: Any) -> str:
    return str(v)[:10]


def _shift(iso: str, months: int) -> str:
    d = date.fromisoformat(iso[:10])
    n = d.year * 12 + d.month - 1 + months
    return date(n // 12, n % 12 + 1, 1).isoformat()


def _days(iso: str) -> int:
    d = date.fromisoformat(iso[:10])
    return calendar.monthrange(d.year, d.month)[1]


def load(read: Read, bound: Callable[[str], str]) -> dict[str, Any]:
    """Everything the bridge reads: the last closed month, the plan path of the next twelve months by month (total,
    upstream revenue, operating cost and G&A), the last six actual months, last year's volumes, the drivers' latest
    values, Brent's pass-through and the named scenarios."""
    last = _m(read(bound("SELECT max(fiscal_period) AS m FROM gl_line"))[0]["m"])
    y = int(last[:4])
    months = [_shift(last, k) for k in range(1, 13)]
    ver = read(
        bound(
            f"""SELECT (SELECT version_id FROM plan_version WHERE version_type = 'latest_estimate' AND fiscal_year = {y}
                    ORDER BY status_date DESC LIMIT 1) AS le,
                   (SELECT version_id FROM plan_version WHERE version_type = 'budget' AND fiscal_year = {y + 1}
                    ORDER BY status_date DESC LIMIT 1) AS bud_next,
                   (SELECT version_id FROM plan_version WHERE version_type = 'budget' AND fiscal_year = {y}
                    ORDER BY status_date DESC LIMIT 1) AS bud"""
        )
    )[0]
    names = {
        str(r["version_id"]): str(r["version_name"])
        for r in read(bound("SELECT version_id, version_name FROM plan_version"))
    }
    ids = [v for v in (ver["le"], ver["bud_next"]) if v]
    lst = ", ".join("'" + str(v).replace("'", "''") + "'" for v in ids) or "''"
    plan: dict[str, dict[str, float]] = {
        m: {"total": 0.0, "up_rev": 0.0, "costs": 0.0} for m in months
    }
    for r in read(
        bound(f"""
        SELECT p.version_id, p.fiscal_period AS m, e.segment, p.pl_line, sum(p.pl_amount_usd_m)::float8 AS v
          FROM plan_line p JOIN cost_centre c USING (cost_centre_id) JOIN legal_entity e USING (entity_id)
         WHERE p.version_id IN ({lst}) AND p.fiscal_period BETWEEN DATE '{months[0]}' AND DATE '{months[-1]}'
         GROUP BY 1, 2, 3, 4""")
    ):
        m = _m(r["m"])
        # the open months of this year from the latest estimate, next year's from its budget
        if (int(m[:4]) == y and r["version_id"] != ver["le"]) or (
            int(m[:4]) == y + 1 and r["version_id"] != ver["bud_next"]
        ):
            continue
        v = float(r["v"])
        plan[m]["total"] += v
        if r["segment"] == "Upstream" and r["pl_line"] == "Revenue":
            plan[m]["up_rev"] += v
        if r["pl_line"] in ("Operating cost", "G&A"):
            plan[m]["costs"] += v
    actual = {
        _m(r["m"]): float(r["v"])
        for r in read(
            bound(f"""
        SELECT fiscal_period AS m, sum(pl_amount_usd_m)::float8 AS v FROM gl_line
         WHERE fiscal_period > DATE '{_shift(last, -6)}' AND fiscal_period <= DATE '{last}' GROUP BY 1""")
        )
    }
    ytd = float(
        read(
            bound(f"""SELECT coalesce(sum(pl_amount_usd_m), 0)::float8 AS v FROM gl_line
         WHERE extract(year FROM fiscal_period) = {y} AND fiscal_period <= DATE '{last}'""")
        )[0]["v"]
    )
    series: dict[str, dict[str, float]] = {}
    for r in read(
        bound(f"""SELECT driver_label, period_month AS m, value::float8 AS v FROM driver_series
         WHERE period_month > DATE '{_shift(last, -12)}' AND period_month <= DATE '{last}'""")
    ):
        series.setdefault(str(r["driver_label"]), {})[_m(r["m"])] = float(r["v"])
    latest = {d: series.get(d, {}).get(last) for d in DRIVERS}
    pt = read(
        bound("""
        WITH r AS (SELECT g.fiscal_period AS m, sum(g.pl_amount_usd_m) AS rev FROM gl_line g
                     JOIN cost_centre c USING (cost_centre_id) JOIN legal_entity e USING (entity_id)
                    WHERE e.segment = 'Upstream' AND g.pl_line = 'Revenue' GROUP BY 1),
        x AS (SELECT r.m, r.rev * 1e6 / (p.value * 1000 * extract(day FROM (r.m + INTERVAL '1 month - 1 day'))) AS per_boe, b.value AS brent
                FROM r JOIN driver_series p ON p.driver_label = 'Upstream production' AND p.period_month = r.m
                JOIN driver_series b ON b.driver_label = 'Brent' AND b.period_month = r.m)
        SELECT regr_slope(per_boe, brent)::float8 AS slope, regr_r2(per_boe, brent)::float8 AS r2, count(*) AS n FROM x""")
    )[0]
    presets: dict[str, dict[str, Any]] = {}
    for r in read(
        bound("""SELECT preset_id, preset_name, description, driver_label, change_pct::float8 AS pct, sort_order, owner_name
                             FROM scenario_preset ORDER BY sort_order, driver_label""")
    ):
        p = presets.setdefault(
            str(r["preset_id"]),
            {
                "id": r["preset_id"],
                "name": r["preset_name"],
                "description": r["description"],
                "owner": r["owner_name"],
                "sort": r["sort_order"],
                "changes": {},
            },
        )
        p["changes"][str(r["driver_label"])] = float(r["pct"])
    return {
        "last_month": last,
        "year": y,
        "months": months,
        "plan": plan,
        "actual": actual,
        "ytd": ytd,
        "volumes": series,
        "latest": latest,
        "pass_through": {"slope": pt["slope"], "r2": pt["r2"], "n": int(pt["n"] or 0)},
        "versions": {
            "le": names.get(str(ver["le"]), ver["le"]),
            "bud_next": names.get(str(ver["bud_next"]), ver["bud_next"]),
            "bud": names.get(str(ver["bud"]), ver["bud"]),
        },
        "presets": sorted(presets.values(), key=lambda p: p["sort"]),
    }


def evaluate(
    ctx: dict[str, Any], changes: dict[str, float] | None = None
) -> dict[str, Any]:
    """The next twelve months with the drivers moved by ``changes`` (driver -> % of its latest month): each driver's
    EBITDA effect per month by its stated arithmetic, the path, and the totals against the plan path."""
    changes = {k: float(v) for k, v in (changes or {}).items() if v}
    months, plan, vol, latest = (
        ctx["months"],
        ctx["plan"],
        ctx["volumes"],
        ctx["latest"],
    )

    def ly(driver: str, m: str) -> float:
        # the same month a year earlier (the volume's own season)
        return vol.get(driver, {}).get(_shift(m, -12), 0.0)

    effect: dict[str, dict[str, float]] = {d: {} for d in DRIVERS}
    slope = ctx["pass_through"]["slope"] or 0.0
    for m in months:
        days = _days(m)
        for d, pct in changes.items():
            base = latest.get(d) or 0.0
            change = base * pct / 100
            if d == "Brent":
                e = slope * ly("Upstream production", m) * 1000 * days * change / 1e6
            elif d == "Crack spread":
                e = ly("Refinery throughput", m) * 1000 * days * change / 1e6
            elif d == "Gas price":
                e = (
                    ly("Midstream throughput", m)
                    * days
                    * MMBTU_PER_MMSCF
                    * change
                    / 1e6
                )
            elif d == "Upstream production":
                e = plan[m]["up_rev"] * pct / 100
            elif d == "Cost inflation":
                e = plan[m]["costs"] * pct / 100
            else:
                continue
            effect[d][m] = e
    path = []
    for m in months:
        base = plan[m]["total"]
        delta = sum(effect[d].get(m, 0.0) for d in DRIVERS)
        path.append(
            {"month": m, "plan": base, "scenario": base + delta, "change": delta}
        )
    tot_plan = sum(p["plan"] for p in path)
    tot_scen = sum(p["scenario"] for p in path)
    y = ctx["year"]
    this_year = [p for p in path if int(p["month"][:4]) == y]
    next_year = [p for p in path if int(p["month"][:4]) == y + 1]
    return {
        "changes": changes,
        "path": path,
        "by_driver": [
            {
                "driver": d,
                "change_pct": changes.get(d, 0.0),
                "from": latest.get(d),
                "to": (latest.get(d) or 0) * (1 + changes.get(d, 0.0) / 100),
                "unit": UNITS[d],
                "effect": sum(effect[d].values()),
                "how": HOW[d],
            }
            for d in DRIVERS
        ],
        "totals": {
            "next12_plan": tot_plan,
            "next12_scenario": tot_scen,
            "next12_change": tot_scen - tot_plan,
            "fy_this_plan": ctx["ytd"] + sum(p["plan"] for p in this_year),
            "fy_this_scenario": ctx["ytd"] + sum(p["scenario"] for p in this_year),
            "next_year_months": len(next_year),
            "next_year_plan": sum(p["plan"] for p in next_year),
            "next_year_scenario": sum(p["scenario"] for p in next_year),
        },
    }


def check(changes: dict[str, float]) -> None:
    """A what-if moves known drivers by at most ±LIMIT_PCT %."""
    unknown = sorted(set(changes) - set(DRIVERS))
    if unknown:
        raise ValueError(f"Not a driver of the bridge: {', '.join(unknown)}")
    for k, v in changes.items():
        if not -LIMIT_PCT <= float(v) <= LIMIT_PCT:
            raise ValueError(f"{k} moves at most ±{LIMIT_PCT:.0f}%")
