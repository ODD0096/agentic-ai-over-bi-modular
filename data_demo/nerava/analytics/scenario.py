"""Fixture B: a repeatable batch calculation over the three 2027 Brent planning decks.

Every input is read from the canonical layer (decks, production plan, plan version, GL balances, AFEs,
carryover allocations); the only parameters are the documented assumptions in config/scenarios.yaml.
Outputs are computed on the fly (nothing is stored as an outcome table). No optimiser, no UI.

Method (per scenario deck, year 2027, group level):
  sold oil (bbl)     = sum over fields of plan net oil (gross plan x effective WI) x (1 - oil loss rate)
  oil revenue        = sum over fields of sold oil x (deck Brent + deck OSP differential of the field's grade)
  EBITDA             = plan EBITDA - plan crude-oil revenue + scenario oil revenue   (gas, NGL, refining, midstream held at plan)
  capex              = plan capex (AUC lines) + approved 2027 carryover allocations - deferral
  deferral           = if Brent < threshold: deferral share x discretionary plan capex (EXPANSION/SUSTAINING AFEs and the
                       unapproved envelope without WBS), else 0
  cash tax           = tax rate x EBITDA (simplified; statutory tax is out of scope)
  OCF                = EBITDA - cash tax;   FCF = OCF - capex - plan interest
  net debt (opening) = borrowings - cash from GL at the last closed period;  closing = opening - FCF + planned distribution
  ND/EBITDA          = closing net debt / EBITDA;  headroom = covenant x EBITDA - closing net debt
  break-even Brent   = Brent at which FCF = 0 on the no-deferral branch
"""

from __future__ import annotations

from typing import Any

import duckdb
import yaml

from .. import settings


def run(con: duckdb.DuckDBPyConnection, plan_version: str = "BUD-2027-WRK", year: int = 2027) -> dict[str, Any]:
    cfg = yaml.safe_load((settings.CONFIG_DIR / "scenarios.yaml").read_text())
    a = cfg["assumptions"]
    loss = float(settings.company()["oil_loss_rate"])
    plan_ver = f"PLAN-{plan_version}"
    fields = con.execute(f"""SELECT p.asset_id, d.grade, sum(p.plan_net_oil_bbl) FROM canon.fact_production_plan_daily p
                             JOIN canon.dim_asset d ON d.id = p.asset_id WHERE p.plan_version = ? AND year(p.plan_date) = {int(year)}
                             GROUP BY ALL ORDER BY 1""", [plan_ver]).fetchall()
    if not fields:
        raise SystemExit(f"no production plan {plan_ver} in the canonical layer")
    sold = {f: round(q * (1 - loss)) for f, _, q in fields}
    grade = {f: g for f, g, _ in fields}
    plan = con.execute("""SELECT -sum(CASE WHEN in_ebitda THEN amount_usd ELSE 0 END),
                                 -sum(CASE WHEN mgmt_line = 'REV_OIL' THEN amount_usd ELSE 0 END),
                                 sum(CASE WHEN account_native = '150200' THEN amount_usd ELSE 0 END),
                                 sum(CASE WHEN account_native = '610100' THEN amount_usd ELSE 0 END)
                          FROM canon.fact_plan WHERE version_id = ? AND fiscal_year = ?""", [plan_version, year]).fetchone()
    plan_ebitda, plan_oil_rev, plan_capex, plan_interest = (float(x or 0) for x in plan)
    disc_types = tuple(a["discretionary_capex_types"])
    disc = float(con.execute(f"""SELECT coalesce(sum(p.amount_usd), 0) FROM canon.fact_plan p LEFT JOIN canon.dim_afe f ON f.wbs_id = p.wbs_id
                                 WHERE p.version_id = ? AND p.fiscal_year = ? AND p.account_native = '150200'
                                 AND (f.afe_type IN {disc_types} OR p.wbs_id IS NULL)""", [plan_version, year]).fetchone()[0])
    carry = float(con.execute("SELECT coalesce(sum(approved_usd), 0) FROM canon.fact_carryover_allocation WHERE status = 'approved' "
                              "AND budget_version = ?", [plan_version]).fetchone()[0])
    last_closed = con.execute("SELECT max(period_id) FROM canon.dim_fiscal_period WHERE status = 'closed'").fetchone()[0]
    debt, cash = (float(x or 0) for x in con.execute("""SELECT -sum(CASE WHEN account_native = '210100' THEN amount_usd ELSE 0 END),
                                                              sum(CASE WHEN account_native = '100100' THEN amount_usd ELSE 0 END)
                                                       FROM canon.fact_gl_line WHERE period_id <= ?""", [last_closed]).fetchone())
    opening_nd = debt - cash
    out = []
    for sc in cfg["scenarios"]:
        deck = sc["deck_id"]
        ver, brent = con.execute("""SELECT version, value FROM canon.fact_price_deck_point WHERE deck_id = ? AND series_id = 'BRENT'
                                    AND period_key = ? ORDER BY version DESC LIMIT 1""", [deck, str(year)]).fetchone()
        osp = dict(con.execute("""SELECT replace(series_id, 'OSP_', ''), value FROM canon.fact_price_deck_point WHERE deck_id = ? AND version = ?
                                  AND series_id LIKE 'OSP_%' AND period_key = ?""", [deck, ver, str(year)]).fetchall())
        oil_rev = sum(sold[f] * round(brent + osp[grade[f]], 4) for f in sold)
        ebitda = plan_ebitda - plan_oil_rev + oil_rev
        deferral = a["deferral_share"] * disc if brent < a["deferral_threshold_brent"] else 0.0
        capex = plan_capex + carry - deferral
        tax = a["cash_tax_rate_on_ebitda"] * ebitda
        ocf = ebitda - tax
        fcf = ocf - capex - plan_interest
        dist = float(a["planned_shareholder_distribution_usd"])
        closing_nd = opening_nd - fcf + dist
        nd_ebitda = closing_nd / ebitda if ebitda else None
        sold_total = sum(sold.values())
        # FCF is linear in Brent on the no-deferral branch: dFCF/dBrent = sold oil x (1 - tax rate)
        breakeven = brent - (fcf - deferral) / (sold_total * (1 - a["cash_tax_rate_on_ebitda"]))
        out.append({"scenario_id": sc["id"], "deck_id": deck, "deck_version": ver, "brent_usd_bbl": brent, "sold_oil_bbl": sold_total,
                    "oil_revenue_usd": round(oil_rev, 2), "ebitda_usd": round(ebitda, 2), "cash_tax_usd": round(tax, 2), "ocf_usd": round(ocf, 2),
                    "capex_usd": round(capex, 2), "capex_deferral_usd": round(deferral, 2), "interest_usd": round(plan_interest, 2),
                    "fcf_usd": round(fcf, 2), "shareholder_distribution_usd": round(dist, 2), "opening_net_debt_usd": round(opening_nd, 2), "closing_net_debt_usd": round(closing_nd, 2),
                    "net_debt_to_ebitda": round(nd_ebitda, 4) if nd_ebitda is not None else None,
                    "covenant_max": a["covenant_max_net_debt_to_ebitda"],
                    "headroom_usd": round(a["covenant_max_net_debt_to_ebitda"] * ebitda - closing_nd, 2),
                    "headroom_x": round(a["covenant_max_net_debt_to_ebitda"] - nd_ebitda, 4) if nd_ebitda is not None else None,
                    "breakeven_brent_fcf_zero": round(breakeven, 2), "sensitivity_oil_revenue_per_usd_bbl": sold_total})
    base = next(x for x in out if x["scenario_id"].endswith("BASE"))
    return {"plan_version": plan_version, "year": year, "inputs": {"plan_ebitda_usd": round(plan_ebitda, 2), "plan_oil_revenue_usd": round(plan_oil_rev, 2),
            "plan_capex_usd": round(plan_capex, 2), "discretionary_capex_usd": round(disc, 2), "approved_carryover_usd": round(carry, 2),
            "plan_interest_usd": round(plan_interest, 2), "borrowings_usd": round(debt, 2), "cash_usd": round(cash, 2), "net_debt_as_of": last_closed,
            "assumptions": a}, "base_reproduces_plan_oil_revenue": abs(base["oil_revenue_usd"] - plan_oil_rev) < 1000.0, "results": out}
