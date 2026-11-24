"""Non-operated JV operator data: JIB (joint interest billing), cash calls, partner invoices, production
allocation, operator budgets and disputes.

Two deliberate, visible differences (fixture C):
* JV-QAT: NEG's WI rose from 30% to 32.5% on 2026-07-01, but the operator kept billing at 30% for
  Jul-Oct 2026 -> NEG's billed share is lower than its effective-dated share (dispute DSP-QJV-2026-01).
* JV-UAE: the Sep 2026 JIB carries a USD 9.0m gross workover that NEG disputes as not AFE-approved
  (DSP-UJV-2026-02); NEG books the billing as received and the dispute stays open.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .. import settings
from ..util import cents, days, month_end, months, period, rhalf, rnorm, split_int
from .master import wi_on

COST_CODES = [("OPX-100", "Field operations", 0.45), ("OPX-200", "Maintenance", 0.25), ("OPX-300", "Well services", 0.10),
              ("OPX-400", "Operator overhead", 0.10), ("OPX-500", "HSE and security", 0.10)]
QJV_WI_ERROR = (date(2026, 7, 1), date(2026, 10, 31), 0.30)
UJV_DISPUTE = (date(2026, 9, 1), 900_000_000)  # gross USD cents
PACKAGE_LAG = 4


class JV:
    def __init__(self, p: settings.Params, m: dict[str, list[dict[str, Any]]], ops: Any, capex: Any):
        self.p, self.m = p, m
        self.jib, self.cash_calls, self.partner_invoices, self.allocation, self.budget, self.disputes = [], [], [], [], [], []
        self.wi_published = []
        for j in m["jv"]:
            fid = j["field"]
            for mo in months(p.history_start, p.as_of):
                if month_end(mo) + timedelta(days=PACKAGE_LAG) > p.as_of:
                    continue  # the operator package for a month arrives on day 4 of the next month
                ds = list(days(mo, month_end(mo)))
                g_oil = sum(ops.fd[(fid, d)]["gross_oil_bbl"] for d in ds)
                g_gas = sum(ops.fd[(fid, d)]["gross_gas_mscf"] for d in ds)
                boe = g_oil + g_gas / 6
                wi_true = wi_on(m, fid, month_end(mo))
                wi_billed = wi_true
                if j["id"] == "JV-QAT" and QJV_WI_ERROR[0] <= mo <= QJV_WI_ERROR[1]:
                    wi_billed = QJV_WI_ERROR[2]
                gross_c = cents(boe * j["opex_usd_per_boe"] * (1 + 0.04 * rnorm("jvopx", j["id"], mo)))
                parts = split_int(gross_c, [c[2] for c in COST_CODES])
                lines = [(c[0], c[1], amt, None) for c, amt in zip(COST_CODES, parts)]
                if j["id"] == "JV-UAE" and mo == UJV_DISPUTE[0]:
                    lines.append(("OPX-310", "Unbudgeted workover WO-U-0917", UJV_DISPUTE[1], None))
                if j["id"] == "JV-UAE":
                    lines.append(("CPX-900", "Development drilling (capital)", cents(4.0e6 * (1 + 0.05 * rnorm("ujvcap", mo))), None))
                if j["id"] == "JV-QAT":
                    cmp_ = capex.by_key("FX-QJV-CMP")
                    sp = [s for s in capex.spend if s["afe"] == cmp_["id"] and s["period"] == period(mo) and s["kind"] == "actual"]
                    if sp:
                        # AFE is held at NEG share; operator bills gross -> gross = share / true WI.
                        gross_cap = int(round(sp[0]["amount_c"] / wi_true))
                        lines.append(("CPX-710", "Gas compression project (capital)", gross_cap, cmp_["native"]))
                for k, (code, desc, gross, afe_ref) in enumerate(lines, start=1):
                    wi_line = wi_true if (j["id"] == "JV-QAT" and code == "CPX-710") else wi_billed  # capital AFE billed at its own share basis
                    share = rhalf(gross * wi_line)
                    self.jib.append({"jv": j["id"], "operator": j["operator"], "period": period(mo), "line": k, "cost_code": code,
                                     "description": desc, "gross_c": gross, "partner": j["neg_entity"], "wi_applied": wi_line,
                                     "wi_effective": wi_true, "share_c": share, "afe_ref": afe_ref, "capital": code.startswith("CPX"),
                                     "billing_date": month_end(mo) + timedelta(days=PACKAGE_LAG), "ccy": "USD"})
                billed = sum(x["share_c"] for x in self.jib if x["jv"] == j["id"] and x["period"] == period(mo))
                called = int(round(billed * (1 + 0.03 * rnorm("cc", j["id"], mo)), -5))
                self.cash_calls.append({"cash_call_id": f"CC-{j['operator']}-{mo:%Y%m}", "jv": j["id"], "period": period(mo),
                                        "partner": j["neg_entity"], "called_c": called, "due_date": mo, "ccy": "USD"})
                self.partner_invoices.append({"invoice_no": f"JIB-{j['operator']}-{mo:%Y%m}", "jv": j["id"], "period": period(mo),
                                              "partner": j["neg_entity"], "billed_c": billed, "cash_call_applied_c": called,
                                              "net_due_c": billed - called, "invoice_date": month_end(mo) + timedelta(days=PACKAGE_LAG), "ccy": "USD"})
                self.allocation.append({"jv": j["id"], "period": period(mo), "gross_oil_bbl": g_oil, "gross_gas_mscf": g_gas,
                                        "partner": j["neg_entity"], "wi": wi_true, "entitlement_oil_bbl": rhalf(g_oil * wi_true),
                                        "entitlement_gas_mscf": rhalf(g_gas * wi_true)})
                self.wi_published.append({"jv": j["id"], "period": period(mo), "partner": j["neg_entity"], "wi": wi_billed})
            # Operator annual budget (gross) per year present in the horizon + next year (2027 v1, revised v2 in the incremental).
            for y in sorted({mo.year for mo in months(p.history_start, p.as_of)} | {2027}):
                for mo in months(date(y, 1, 1), date(y, 12, 1)):
                    co, cg = ops.cap(fid, mo)
                    boe_plan = (co + cg / 6) * 30.4
                    for code, desc, w in COST_CODES:
                        self.budget.append({"jv": j["id"], "budget_year": y, "version": 1, "period": period(mo), "cost_code": code,
                                            "gross_c": cents(boe_plan * j["opex_usd_per_boe"] * w), "status": "approved" if y < 2027 else "proposed"})
        diff = sum(rhalf(x["gross_c"] * x["wi_effective"]) - x["share_c"] for x in self.jib
                   if x["jv"] == "JV-QAT" and not x["capital"] and x["wi_applied"] != x["wi_effective"])
        if diff:
            self.disputes.append({"dispute_id": "DSP-QJV-2026-01", "jv": "JV-QAT", "raised_on": date(2026, 8, 18), "periods": "2026-07..2026-10",
                                  "kind": "WI_MISMATCH", "amount_c": diff, "status": "open",
                                  "description": "Operator billed NEG at 30.0% WI after the 2026-07-01 pre-emption raised it to 32.5%"})
        if any(x["cost_code"] == "OPX-310" for x in self.jib):
            self.disputes.append({"dispute_id": "DSP-UJV-2026-02", "jv": "JV-UAE", "raised_on": date(2026, 10, 14), "periods": "2026-09",
                                  "kind": "NON_CHARGEABLE", "amount_c": int(round(UJV_DISPUTE[1] * wi_on(m, "FLD-UAE-JV", date(2026, 9, 30)))),
                                  "status": "open", "description": "Workover WO-U-0917 billed without an approved AFE; NEG share disputed"})
