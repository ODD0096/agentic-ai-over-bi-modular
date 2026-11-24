"""EBITDA budget-to-actual driver decomposition (FINANCIAL_LOGIC.md §11).

Contribution of a line to EBITDA = -signed USD amount (credits are income). For a period and a scope:

* Revenue lines (management lines REV_OIL, REV_GAS) are grouped by (profit centre = field, product):
    P_b = budget revenue / budget quantity           V_b = budget quantity
    R_a = actual revenue at budget FX rates          V_a = actual invoiced quantity
    price effect  = R_a - P_b x V_a
    volume effect = (V_a - V_b) x P_b                (if a group has no budget: whole R_a is volume)
* Lifting/intervention effect = actual (at budget FX) - budget, over lines whose bridge category is LIFT_INTERV.
* FX effect = actual at actual (dated) rates - actual at budget rates, over every EBITDA line.
* Other effect = actual (at budget FX) - budget, over all remaining EBITDA lines.

price + volume + lifting/intervention + FX + other = actual EBITDA - budget EBITDA (exact identity).
"Actual at budget FX" of a line = cents(transaction amount x the version's planning rate for its currency).
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable

from ..util import cents


def decompose(actual: Iterable[dict[str, Any]], budget: Iterable[dict[str, Any]], budget_rates: dict[str, float],
              line_of: dict[str, str], bridge_of: dict[str, str | None]) -> dict[str, float]:
    rev = {"REV_OIL", "REV_GAS"}
    a_rev: dict[tuple[str, str], list[float]] = defaultdict(lambda: [0.0, 0.0])
    b_rev: dict[tuple[str, str], list[float]] = defaultdict(lambda: [0.0, 0.0])
    a_cat: dict[str, float] = defaultdict(float)
    b_cat: dict[str, float] = defaultdict(float)
    act_usd = act_br = bud = 0
    for x in actual:
        ml = line_of[x["acct"]]
        if bridge_of.get(ml) is None:
            continue
        c_usd = -x["usd"]
        c_br = -cents(x["amt"] / 100 * budget_rates[x["ccy"]])
        act_usd += c_usd
        act_br += c_br
        if ml in rev:
            g = a_rev[(x["pc"], x["product"])]
            g[0] += x["qty"] or 0
            g[1] += c_br
        else:
            a_cat[bridge_of[ml]] += c_br
    for x in budget:
        ml = line_of[x["acct"]]
        if bridge_of.get(ml) is None:
            continue
        c = -x["usd"]
        bud += c
        if ml in rev:
            g = b_rev[(x["pc"], x["product"])]
            g[0] += x["qty"] or 0
            g[1] += c
        else:
            b_cat[bridge_of[ml]] += c
    price = volume = 0.0
    for k in set(a_rev) | set(b_rev):
        qa, ra = a_rev.get(k, [0.0, 0.0])
        qb, rb = b_rev.get(k, [0.0, 0.0])
        if qb:
            pb = rb / qb
            price += ra - pb * qa
            volume += (qa - qb) * pb
        else:
            volume += ra - rb
    li = a_cat.get("LIFT_INTERV", 0.0) - b_cat.get("LIFT_INTERV", 0.0)
    other = sum(v for k, v in a_cat.items() if k != "LIFT_INTERV") - sum(v for k, v in b_cat.items() if k != "LIFT_INTERV")
    fx = act_usd - act_br
    res = {"budget_ebitda": bud / 100, "actual_ebitda": act_usd / 100, "price": price / 100, "volume": volume / 100,
           "lift_interv": li / 100, "fx": fx / 100, "other": other / 100}
    res["variance"] = res["actual_ebitda"] - res["budget_ebitda"]
    res["residual"] = res["variance"] - (res["price"] + res["volume"] + res["lift_interv"] + res["fx"] + res["other"])
    return res


TARGETS = {"budget_ebitda": 468.0e6, "actual_ebitda": 431.0e6, "price": 26.0e6, "volume": -44.0e6,
           "lift_interv": -11.0e6, "fx": -3.0e6, "other": -5.0e6}
TOLERANCE_USD = 1000.0  # documented: each component within USD 1,000 of target (driven by 4-decimal unit prices)
