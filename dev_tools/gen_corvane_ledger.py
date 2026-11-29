"""Corvane Energy Group (fictional): the ledger part of the Budgeting & FP&A contract, for the three-statement engine.

Corvane's generator (``gen_corvane_fpa.py``) writes a P&L ledger (``erp_fin.gl_line``, ``erp_fin.below_ebitda``), capex,
headcount and FX, but no balance sheet. This step derives one from those rows and writes schema ``ledger`` in
``corvane_energy_group`` in the contract's own shape (``modules/budgeting_fpa/data/contract.yaml``), which the binding
maps one to one. Everything is SYNTHETIC, like the rest of Corvane:

- P&L: the ledger's own postings, by period, entity, cost centre and account (USD m → USD); depreciation, finance costs
  and income tax from ``below_ebitda``. Staff costs (690100) are personnel; the other G&A and operating costs are
  other opex.
- Balance sheet, per entity and month-end: receivables, inventory and payables from fixed days (DSO 35, DIO 15, DPO 40
  of the month's revenue and costs), accrued payroll half a month of staff costs, PP&E rolled from capex and
  depreciation, a term loan repaid monthly, fixed other assets and liabilities, equity rolled with the month's net
  profit, and cash as the balancing line (so the balance sheet ties and cash moves with profit, capex and working
  capital). The opening position (January 2024) is a SAMPLE ASSUMPTION stated in ``OPENING``.
- The FP&A plan (``seed_store``): treasury policies derived from the ledger, a working forecast version with drivers
  from the last three closed months, a flat workforce plan, and capex from the capex latest estimate.

Run inside the backend container, after the generator (the daily refresh does): ``python -m dev_tools.gen_corvane_ledger``.
Deterministic: no randomness, no clock.
"""

from __future__ import annotations

import os
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any

TENANT = DB = "corvane_energy_group"
CCY = "USD"
M = Decimal(1_000_000)
DSO, DIO, DPO = Decimal(35), Decimal(15), Decimal(40)
#: the opening position, January 2024 (SAMPLE ASSUMPTION): PP&E as months of depreciation, loan and other balances as a
#: share of opening PP&E, cash as months of revenue
OPENING = {"ppe_months_of_depreciation": 120, "loan_share_of_ppe": Decimal("0.25"), "loan_months": 120,
           "other_assets_share": Decimal("0.02"), "other_liabilities_share": Decimal("0.03"),
           "cash_months_of_revenue": Decimal("1.5")}
ACCOUNT_LINE = {"Revenue": "revenue", "Cost of sales": "cogs", "Operating cost": "other_opex", "G&A": "other_opex"}
STAFF = "690100"
BELOW = {"Depreciation and amortisation": ("DA", "depreciation"), "Finance costs": ("FIN", "interest"),
         "Income tax": ("TAX", "tax")}
BS = {"cash": ("100000", "Cash and equivalents", "debit"), "ar": ("120000", "Trade receivables", "debit"),
      "inventory": ("130000", "Inventory", "debit"), "ppe": ("150000", "Property, plant and equipment", "debit"),
      "other_assets": ("190000", "Other assets", "debit"), "ap": ("200000", "Trade payables", "credit"),
      "accrued_payroll": ("210000", "Accrued payroll", "credit"), "debt": ("250000", "Term loan", "credit"),
      "facility": ("260000", "Revolving facility", "credit"), "other_liabilities": ("290000", "Other liabilities", "credit"),
      "equity": ("300000", "Equity and retained earnings", "credit")}
SRC = "corvane_erp_finance"


def _dsn(db: str) -> str:
    return (f"host={os.environ.get('POSTGRES_HOST', 'postgres')} port={os.environ.get('POSTGRES_PORT', '5432')} "
            f"user={os.environ.get('POSTGRES_USER', 'postgres')} password={os.environ.get('POSTGRES_PASSWORD', '')} "
            f"dbname={db}")


def per(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def days(p: str) -> int:
    y, m = int(p[:4]), int(p[5:7])
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return (nxt - date(y, m, 1)).days


def build(c: Any) -> dict[str, list[tuple[Any, ...]]]:
    """Every ledger table as rows, from Corvane's own generated tables."""
    ents = c.execute("SELECT entity_id, entity_name, entity_short_name, segment FROM erp_fin.legal_entity "
                     "ORDER BY entity_id").fetchall()
    ccs = c.execute("SELECT cost_centre_id, cost_centre_name, entity_id FROM erp_fin.cost_centre ORDER BY 1").fetchall()
    cc_ent = {cc: e for cc, _n, e in ccs}
    accts = c.execute("SELECT account_id, account_name, account_class FROM erp_fin.gl_account ORDER BY 1").fetchall()
    line_of = {a: ("personnel" if a == STAFF else ACCOUNT_LINE[k]) for a, _n, k in accts}
    pl_rows = c.execute("SELECT fiscal_period, cost_centre_id, account_id, sum(pl_amount_usd_m), count(*) "
                        "FROM erp_fin.gl_line GROUP BY 1, 2, 3 ORDER BY 1, 2, 3").fetchall()
    below = c.execute("SELECT fiscal_period, entity_id, pl_line, amount_usd_m FROM erp_fin.below_ebitda "
                      "ORDER BY 1, 2, 3").fetchall()
    capex = {(e, per(p)): Decimal(a or 0) for e, p, a in c.execute(
        "SELECT entity_id, fiscal_period, actual_usd_m FROM capex.capex_monthly WHERE actual_usd_m IS NOT NULL")}
    periods = sorted({per(p) for p, *_ in pl_rows})
    t: dict[str, list[tuple[Any, ...]]] = defaultdict(list)
    t["company"].append(("CVN", "Corvane Energy Group", CCY, "millions", 1, "Integrated oil & gas", "group"))
    for e, name, short, seg in ents:
        t["legal_entity"].append((e, short.upper()[:8].replace(" ", ""), name, CCY, None, seg))
        t["business_unit"].append((f"bu-{e}", e, f"BU-{e.upper()}", short, None))
    for cc, name, e in ccs:
        t["cost_center"].append((cc, f"bu-{e}", cc, name))
    for a, name, _k in accts:
        t["gl_account"].append((a, a, name, "PL", line_of[a], "credit" if line_of[a] == "revenue" else "debit"))
    for label, (code, line) in BELOW.items():
        t["gl_account"].append((code, code, label, "PL", line, "debit"))
    for line, (code, name, side) in BS.items():
        t["gl_account"].append((code, code, name, "BS", line, side))
    last = periods[-1]
    y0, y1 = int(periods[0][:4]), int(last[:4]) + 1
    for y in range(y0, y1 + 1):
        for m in range(1, 13):
            p = f"{y:04d}-{m:02d}"
            ps, pe = date(y, m, 1), date(y + (m == 12), m % 12 + 1, 1)
            closed = p <= last
            t["fiscal_period"].append((p, ps, date.fromordinal(pe.toordinal() - 1), y,
                                       "closed" if closed else ("open" if p == _next(last) else "future"),
                                       f"{per(pe)}-05 00:00:00+00" if closed else None))
    # P&L
    flows: dict[tuple[str, str], dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for p, cc, a, amt, n in pl_rows:
        pp, e, line = per(p), cc_ent[cc], line_of[a]
        t["pl_actual"].append((pp, e, f"bu-{e}", cc, a, line, (Decimal(amt) * M).quantize(Decimal("0.01")), SRC,
                               f"gl_line:{pp}:{cc}:{a}:{n}", date(int(pp[:4]), int(pp[5:7]), 1), CCY))
        flows[(e, pp)][line] += Decimal(amt) * M
    for p, e, label, amt in below:
        pp = per(p)
        code, line = BELOW[label]
        cc = next(x for x, _n, ee in ccs if ee == e)
        t["pl_actual"].append((pp, e, f"bu-{e}", cc, code, line, (Decimal(amt) * M).quantize(Decimal("0.01")), SRC,
                               f"below_ebitda:{pp}:{e}:{code}", date(int(pp[:4]), int(pp[5:7]), 1), CCY))
        flows[(e, pp)][line] += Decimal(amt) * M
    # balance sheet, rolled month by month (cash balances it)
    for e, *_ in ents:
        f0 = flows[(e, periods[0])]
        ppe = -f0["depreciation"] * OPENING["ppe_months_of_depreciation"]
        loan0 = ppe * OPENING["loan_share_of_ppe"]
        repay = loan0 / OPENING["loan_months"]
        oth_a, oth_l = ppe * OPENING["other_assets_share"], ppe * OPENING["other_liabilities_share"]
        cash0 = f0["revenue"] * OPENING["cash_months_of_revenue"]
        equity = None
        for k, p in enumerate(periods):
            f = flows[(e, p)]
            d = Decimal(days(p))
            ar = f["revenue"] * DSO / d
            inv = -f["cogs"] * DIO / d
            ap = -(f["cogs"] + f["other_opex"]) * DPO / d
            accr = -f["personnel"] / 2
            ppe = ppe + capex.get((e, p), Decimal(0)) * M + f["depreciation"] if k else ppe
            debt = loan0 - repay * k
            profit = sum(f[x] for x in ("revenue", "cogs", "personnel", "other_opex", "depreciation", "interest", "tax"))
            if equity is None:  # the opening equity makes the first month's cash the stated opening cash
                equity = cash0 + ar + inv + ppe + oth_a - (ap + accr + debt + oth_l)
            else:
                equity += profit
            c2 = Decimal("0.01")
            bal = {"ar": ar, "inventory": inv, "ppe": ppe, "other_assets": oth_a, "ap": ap, "accrued_payroll": accr,
                   "debt": debt, "facility": Decimal(0), "other_liabilities": oth_l, "equity": equity}
            bal = {k: v.quantize(c2) for k, v in bal.items()}
            # cash balances the rounded lines, so the balance sheet ties to the cent
            bal["cash"] = (bal["ap"] + bal["accrued_payroll"] + bal["debt"] + bal["facility"] + bal["other_liabilities"]
                           + bal["equity"] - (bal["ar"] + bal["inventory"] + bal["ppe"] + bal["other_assets"]))
            for line, v in bal.items():
                t["bs_balance"].append((p, e, BS[line][0], line, v, "synthetic_balance_sheet",
                                        f"bs:{p}:{e}:{line}", date(int(p[:4]), int(p[5:7]), 1), CCY))
    # headcount, per entity, business unit and cost centre (department)
    hc = c.execute("SELECT cost_centre_id, headcount_month, fte, payroll_usd_m FROM hr.headcount_monthly "
                   "ORDER BY 1, 2").fetchall()
    prev: dict[str, Decimal] = {}
    for cc, month, fte, pay in hc:
        p, e = per(month), cc_ent.get(cc)
        if not e:
            continue
        o = prev.get(cc, Decimal(fte))
        cl = Decimal(fte)
        t["headcount_monthly"].append((p, e, f"bu-{e}", cc, o, max(cl - o, 0), max(o - cl, 0), 0, 0, cl,
                                       (Decimal(pay) * M).quantize(Decimal("0.01")), Decimal(0), Decimal(0), Decimal(0),
                                       date(int(p[:4]), int(p[5:7]), 1)))
        prev[cc] = cl
    for e, *_ in ents:
        last_debt = next(r[4] for r in reversed(t["bs_balance"]) if r[1] == e and r[3] == "debt")
        t["debt_facility"].append((f"TL-{e.upper()}", e, "term_loan", loan0_of(t, e), last_debt, None,
                                   date(2034, 1, 31), None))
    for month, pair, _budget, actual in c.execute("SELECT rate_month, currency_pair, budget_rate, actual_average_rate "
                                                  "FROM mkt.fx_rate_monthly ORDER BY 1, 2"):
        base, quote = pair.split("/")
        t["fx_rate"].append((month, quote, base, (Decimal(1) / Decimal(actual)).quantize(Decimal("0.000001")),
                             "synthetic"))
    return t


def loan0_of(t: dict[str, list[tuple[Any, ...]]], e: str) -> Decimal:
    return next(r[4] for r in t["bs_balance"] if r[1] == e and r[3] == "debt")


def _next(p: str) -> str:
    y, m = int(p[:4]), int(p[5:7])
    return f"{y + (m == 12):04d}-{m % 12 + 1:02d}"


COLS = {
    "company": "company_id text, company_name text, reporting_currency text, amount_scale text, "
               "fiscal_year_start_month int, sector text, entity_type text",
    "legal_entity": "entity_id text, entity_code text, entity_name text, functional_currency text, parent_entity_id text, "
                    "segment text",
    "business_unit": "bu_id text, entity_id text, bu_code text, bu_name text, owner_email text",
    "cost_center": "cost_center_id text, bu_id text, cc_code text, cc_name text",
    "gl_account": "account_id text, account_code text, account_name text, statement text, line text, normal_sign text",
    "fiscal_period": "period text, period_start date, period_end date, fiscal_year int, status text, closed_at timestamptz",
    "pl_actual": "period text, entity_id text, bu_id text, cost_center_id text, account_id text, line text, "
                 "amount numeric(18,2), source_system text, source_record_id text, period_start date, currency text",
    "bs_balance": "period text, entity_id text, account_id text, line text, balance numeric(18,2), source_system text, "
                  "source_record_id text, period_start date, currency text",
    "headcount_monthly": "period text, entity_id text, bu_id text, department text, opening_fte numeric, hires numeric, "
                         "exits numeric, transfers_in numeric, transfers_out numeric, closing_fte numeric, "
                         "payroll_cost numeric(18,2), benefits_cost numeric(18,2), bonus_accrual numeric(18,2), "
                         "bonus_paid numeric(18,2), period_start date",
    "debt_facility": "facility_id text, entity_id text, facility_kind text, limit_amount numeric(18,2), "
                     "drawn_amount numeric(18,2), rate_pct numeric, maturity_date date, monthly_repayment numeric(18,2)",
    "fx_rate": "rate_date date, from_currency text, to_currency text, rate numeric, source text",
    # entities Corvane does not have: empty, in the contract's shape (not provided, never invented)
    "driver_actual": "period text, entity_id text, driver_code text, value numeric, unit text, source_system text",
    "pr_line": "pr_id text, pr_line_no int, entity_id text, cost_center_id text, budget_code text, amount numeric(18,2), status text, created_on date, requester_email text",
    "po_line": "po_id text, po_line_no int, pr_id text, pr_line_no int, supplier_name text, budget_code text, amount numeric(18,2), status text, created_on date",
    "goods_receipt": "gr_id text, po_id text, po_line_no int, amount numeric(18,2), received_on date, reversal_of_gr_id text",
    "ap_invoice": "invoice_id text, po_id text, po_line_no int, amount numeric(18,2), invoice_date date, gl_journal_id text, status text",
    "position": "position_id text, entity_id text, bu_id text, department text, job_title text, grade text, fte numeric, status text, annual_cost numeric(18,2), start_date date",
    "external_series": "series_id text, series_name text, unit text, period text, value numeric, published_on date, source text",
}


def write(t: dict[str, list[tuple[Any, ...]]]) -> dict[str, int]:
    """Replace schema ``ledger`` (only it) with the rows, and let the warehouse's read-only role read it."""
    import psycopg  # noqa: PLC0415

    with psycopg.connect(_dsn(DB)) as c:
        c.execute("DROP SCHEMA IF EXISTS ledger CASCADE")
        c.execute("CREATE SCHEMA ledger")
        c.execute("COMMENT ON SCHEMA ledger IS 'Corvane (fictional): the FP&A contract ledger part, derived from the "
                  "synthetic ERP ledger by dev_tools/gen_corvane_ledger.py; the balance sheet is synthetic.'")
        for name, cols in COLS.items():
            c.execute(f"CREATE TABLE ledger.{name} ({cols})")
            with c.cursor().copy(f"COPY ledger.{name} FROM STDIN") as cp:
                for r in t.get(name, []):
                    cp.write_row(r)
        if c.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (f"ro_{DB}",)).fetchone():
            c.execute(f"GRANT USAGE ON SCHEMA ledger TO ro_{DB}")
            c.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA ledger TO ro_{DB}")
    return {k: len(v) for k, v in t.items()}


def plan_fixture(c: Any, t: dict[str, list[tuple[Any, ...]]]) -> dict[str, Any]:
    """The FP&A plan fixture: policies from the ledger, drivers from the last three closed months, a flat workforce plan
    and capex from the capex latest estimate."""
    closed = [r[0] for r in t["fiscal_period"] if r[4] == "closed"]
    cut, last3 = closed[-1], closed[-3:]
    fwd = []
    p = cut
    for _ in range(12):
        p = _next(p)
        fwd.append(p)
    flows: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for r in t["pl_actual"]:
        if r[0] in last3:
            flows[(r[1], r[5])] += r[6]
    ents = [r[0] for r in t["legal_entity"]]
    drivers = []
    for e in ents:
        rev = flows[(e, "revenue")] / 3
        cogs_pct = (-flows[(e, "cogs")] / 3 / rev * 100) if rev else Decimal(0)
        opex = -flows[(e, "other_opex")] / 3
        debt = [r for r in t["bs_balance"] if r[1] == e and r[3] == "debt"]
        repay = debt[-2][4] - debt[-1][4]
        vals = {"revenue": rev, "cogs_pct": cogs_pct, "other_opex": opex, "dso_days": DSO, "dio_days": DIO,
                "dpo_days": DPO, "inflation_pct": Decimal(0), "scheduled_repayment": repay}
        units = {"revenue": "USD/month", "cogs_pct": "%", "other_opex": "USD/month", "dso_days": "days",
                 "dio_days": "days", "dpo_days": "days", "inflation_pct": "%", "scheduled_repayment": "USD/month"}
        for d, v in vals.items():
            drivers.append({"driver_id": d, "name": d.replace("_", " ").capitalize(), "section": "planning",
                            "unit": units[d], "entity_id": e, "owner_role": "fpa_analyst", "min": 0.0, "max": 0.0,
                            "exposure": d, "source": f"average of {last3[0]}…{cut} (ledger)" if d in
                            ("revenue", "cogs_pct", "other_opex") else "SAMPLE ASSUMPTION",
                            "engine_input": True, "values": {pp: float(round(v, 6)) for pp in fwd}})
    wf = []
    last_hc = [r for r in t["headcount_monthly"] if r[0] == cut]
    for r in last_hc:
        unit_cost = (r[10] / r[9]) if r[9] else Decimal(0)
        for pp in fwd:
            wf.append({"entity_id": r[1], "bu_id": r[2], "department": r[3], "period": pp, "hires": 0, "exits": 0,
                       "transfers_in": 0, "transfers_out": 0, "cost_per_fte_month": float(round(unit_cost, 2)),
                       "benefits_pct": 0.0, "bonus_pct": 0.0})
    # the capex latest estimate where there is one, else the month's capex budget
    capex = [{"entity_id": e, "period": per(p), "amount": float(Decimal(v) * M),
              "project": "Capex latest estimate" if le is not None else "Capex budget", "status": "approved"}
             for e, p, le, v in c.execute("SELECT entity_id, fiscal_period, latest_estimate_usd_m, "
                                          "coalesce(latest_estimate_usd_m, budget_usd_m) FROM capex.capex_monthly "
                                          "WHERE coalesce(latest_estimate_usd_m, budget_usd_m) IS NOT NULL ORDER BY 1, 2")
             if per(p) in fwd]
    pbt = sum(flows[(e, x)] for e in ents for x in ("revenue", "cogs", "personnel", "other_opex", "depreciation",
                                                       "interest"))
    tax = -sum(flows[(e, "tax")] for e in ents)
    dep = -sum(flows[(e, "depreciation")] for e in ents) / 3
    ppe = sum(r[4] for r in t["bs_balance"] if r[0] == cut and r[3] == "ppe")
    interest = -sum(flows[(e, "interest")] for e in ents) / 3
    debt = sum(r[4] for r in t["bs_balance"] if r[0] == cut and r[3] == "debt")
    return {"synthetic": True, "tenant_id": TENANT, "cutoff": cut, "currency": CCY, "amount_scale": "millions",
            "policies": {"cash_floor": 500_000_000.0, "facility_limit": 1_000_000_000.0, "facility_rate_pct": 6.0,
                         "debt_rate_pct": float(round(interest * 12 / debt * 100, 4)) if debt else 6.0,
                         "tax_rate": float(round(tax / pbt, 6)) if pbt > 0 else 0.25,
                         "depreciation_rate_annual": float(round(dep * 12 / ppe, 6)) if ppe else 0.08,
                         "auto_repay_facility": True, "bonus_payment_month": 3},
            "drivers": drivers, "workforce_plan": wf, "capex_plan": capex, "budgets": []}


def seed_store(fx: dict[str, Any], admin: str) -> dict[str, Any]:
    """Treasury policies into the organisation's FP&A settings (only those keys) and the working forecast version."""
    from auto_ontology.server.fpa import seed, settings  # noqa: PLC0415

    cur = settings.current(TENANT)
    body = settings.model(TENANT).model_dump()
    pol = fx["policies"]
    body["general"].update({"base_currency": CCY, "display_scale": "millions"})
    body["treasury"].update({"minimum_cash": pol["cash_floor"], "facility_limit": pol["facility_limit"],
                             "facility_rate_pct": pol["facility_rate_pct"], "debt_rate_pct": pol["debt_rate_pct"],
                             "tax_rate_pct": round(pol["tax_rate"] * 100, 6),
                             "depreciation_rate_annual_pct": round(pol["depreciation_rate_annual"] * 100, 6),
                             "auto_repay_facility": True})
    if settings.model(TENANT).treasury.minimum_cash is None:
        settings.save(TENANT, admin, body, "Corvane ledger part (synthetic): treasury policies derived from the ledger.",
                      cur["version"])
    return seed.seed_plans(TENANT, fx)


def main() -> None:
    import psycopg  # noqa: PLC0415

    with psycopg.connect(_dsn(DB)) as c:
        t = build(c)
        fx = plan_fixture(c, t)
    print("ledger rows:", write(t))  # noqa: T201
    admin = os.environ.get("CORVANE_ADMIN_ID")
    if admin:
        print("plan:", seed_store(fx, admin))  # noqa: T201


if __name__ == "__main__":
    main()
