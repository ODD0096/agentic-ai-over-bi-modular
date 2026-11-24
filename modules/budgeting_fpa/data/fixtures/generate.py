#!/usr/bin/env python3
"""SYNTHETIC demo data for the Budgeting & FP&A module: two fictional companies, two warehouses, two plan fixtures.

* Cedarline Group (EUR, shown in thousands): warehouse database ``cedarline_group``, ``plan_cedarline_group.json``
* Qarnet Energy Group (AED, shown in millions): warehouse database ``qarnet_energy_group``, ``plan_qarnet_energy_group.json``

Both are generated deterministically from the Planning & Performance mock-up seeds (Finance Intelligence repository,
``mockup/api/mockup_api/seed.py``, ``seed_budget.py``, ``seed_workforce.py``, ``seed_capex.py``, ``seed_scenarios.py``
and ``og_data.py``). Every seed figure that is reused is copied below next to its source; everything the seeds lack is
synthetic and listed in README.md. Nothing here is real financial information; the companies are fictional.

Usage::

    python generate.py                  # write plan_<tenant>.json next to this file (no database)
    python generate.py --summary        # also print row counts, the in-memory checks and the reference projection
    # load both warehouses inside the backend container (the credentials stay in its environment):
    docker compose exec -T -e DEMO_PG_HOST=postgres auto-ontology python - --load --reset < \\
        modules/budgeting_fpa/data/fixtures/generate.py

Standard library only; psycopg is imported only by ``--load``. The same run gives byte-identical JSON and identical
table contents (fixed seed, stable ids, no clock).
"""

from __future__ import annotations

import argparse
import calendar
import hashlib
import json
import math
import os
import random
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

FIXTURE_VERSION = "fpa-fixture-1"
SEED = 20261112
CUTOFF = "2026-10"
PERIODS = [f"{y}-{m:02d}" for y in (2025, 2026, 2027) for m in range(1, 13)]
ACTUAL = [p for p in PERIODS if p <= CUTOFF]
FORWARD = [p for p in PERIODS if "2026-11" <= p <= "2027-10"]
P26 = [p for p in PERIODS if p.startswith("2026")]
LABEL = "SYNTHETIC DEMO DATA - fictional company, not real financial information"
DATABASES = ("cedarline_group", "qarnet_energy_group")
ROLES = ("head_fpa", "cfo", "fpa_analyst", "financial_controller", "budget_owner", "data_steward", "hr_partner",
         "treasury", "strategy_analyst", "project_owner", "fpa_publisher", "investment_committee", "auditor")
ENGINE_DRIVERS = ("volume", "price", "revenue", "cogs_pct", "other_opex", "inflation_pct", "dso_days", "dio_days",
                  "dpo_days", "scheduled_repayment")
CENT = Decimal("0.01")
D0 = Decimal(0)


# ----------------------------------------------------------------------------------------------------------- helpers
def dec(x: Any) -> Decimal:
    return x if isinstance(x, Decimal) else Decimal(str(x))


def q(x: Any) -> Decimal:
    """Money to the cent."""
    return dec(x).quantize(CENT, ROUND_HALF_UP)


def days(p: str) -> int:
    return calendar.monthrange(int(p[:4]), int(p[5:]))[1]


def p_start(p: str) -> date:
    return date(int(p[:4]), int(p[5:]), 1)


def p_end(p: str) -> date:
    return date(int(p[:4]), int(p[5:]), days(p))


def on(p: str, day: int) -> date:
    return date(int(p[:4]), int(p[5:]), min(day, days(p)))


def mnum(p: str) -> int:
    return int(p[5:])


def rng(tenant: str, purpose: str) -> random.Random:
    return random.Random(f"{SEED}:{tenant}:{purpose}")  # str seeds hash with sha512: stable across runs


def split(total: Any, weights: list[float]) -> list[Decimal]:
    """Split an amount over weights; the parts sum to the total to the cent (largest remainder)."""
    cents = int((dec(total) * 100).to_integral_value(ROUND_HALF_UP))
    sign, cents = (-1 if cents < 0 else 1), abs(cents)
    w = [max(0.0, float(x)) for x in weights]
    if sum(w) <= 0:
        w = [1.0] * len(w)
    raw = [cents * x / sum(w) for x in w]
    base = [int(math.floor(r)) for r in raw]
    for i in sorted(range(len(raw)), key=lambda i: (-(raw[i] - base[i]), i))[: cents - sum(base)]:
        base[i] += 1
    return [Decimal(sign * b) / 100 for b in base]


def split_int(total: int, weights: list[float]) -> list[int]:
    raw = [total * w / sum(weights) for w in weights]
    base = [int(math.floor(r)) for r in raw]
    for i in sorted(range(len(raw)), key=lambda i: (-(raw[i] - base[i]), i))[: total - sum(base)]:
        base[i] += 1
    return base


def money(x: Any) -> float:
    return float(q(x))


# ------------------------------------------------------------------------------------------------- warehouse layout
N2 = "numeric(18,2)"
DDL: dict[str, tuple[list[tuple[str, str]], tuple[str, ...], str]] = {
    "erp_master.company": ([("comp_code", "text"), ("comp_name", "text"), ("rep_currency", "text"), ("amount_scale", "text"),
                            ("fy_start_month", "integer"), ("sector", "text"), ("entity_type", "text"), ("data_label", "text")],
                           ("comp_code",), "Company master, one row. SYNTHETIC: a fictional company."),
    "erp_master.legal_entity": ([("le_id", "text"), ("le_code", "text"), ("le_name", "text"), ("func_currency", "text"),
                                 ("parent_le_id", "text"), ("segment", "text"), ("country", "text")],
                                ("le_id",), "Legal entities (company codes). SYNTHETIC."),
    "erp_master.business_unit": ([("bu_id", "text"), ("le_id", "text"), ("bu_code", "text"), ("bu_name", "text"),
                                  ("owner_email", "text")], ("bu_id",), "Business units with their budget owner. SYNTHETIC."),
    "erp_master.cost_center": ([("cc_id", "text"), ("bu_id", "text"), ("cc_code", "text"), ("cc_name", "text")],
                               ("cc_id",), "Cost centres. SYNTHETIC."),
    "erp_master.gl_account": ([("acct_id", "text"), ("acct_code", "text"), ("acct_name", "text"), ("stmt", "text"),
                               ("fpa_line", "text"), ("normal_side", "text")], ("acct_id",),
                              "Chart of accounts: stmt PL/BS, fpa_line = the planning line, normal_side D/C. SYNTHETIC."),
    "erp_master.fiscal_period": ([("period_key", "text"), ("start_date", "date"), ("end_date", "date"), ("fiscal_year", "integer"),
                                  ("period_status", "text"), ("closed_ts", "timestamptz")], ("period_key",),
                                 "Fiscal calendar Jan 2025 - Dec 2027; status C closed, O open, F future. SYNTHETIC."),
    "erp_master.budget_code": ([("budget_code", "text"), ("cc_id", "text"), ("acct_id", "text"), ("descr", "text")],
                               ("budget_code",), "Budget codes per cost centre and account (commitment control). SYNTHETIC."),
    "erp_gl.journal_line": ([("journal_id", "text"), ("line_no", "integer"), ("period_key", "text"), ("posting_date", "date"),
                             ("le_id", "text"), ("bu_id", "text"), ("cc_id", "text"), ("acct_id", "text"), ("amount_dc", N2),
                             ("currency", "text"), ("source_system", "text")], ("journal_id", "line_no"),
                            "Monthly P&L postings, one line per period x entity x BU x cost centre x account. "
                            "amount_dc: debit positive, credit negative. SYNTHETIC."),
    "erp_gl.balance_snapshot": ([("snapshot_id", "text"), ("period_key", "text"), ("le_id", "text"), ("acct_id", "text"),
                                 ("closing_dc", N2), ("currency", "text"), ("source_system", "text")], ("snapshot_id",),
                                "Month-end balance-sheet balances per entity and account; closing_dc debit positive. "
                                "Retained earnings include the result for the year. SYNTHETIC."),
    "erp_proc.purchase_requisition": ([("pr_no", "text"), ("pr_item", "integer"), ("le_id", "text"), ("cc_id", "text"),
                                       ("budget_code", "text"), ("value_lc", N2), ("pr_status", "text"), ("created_date", "date"),
                                       ("requester", "text"), ("item_text", "text")], ("pr_no", "pr_item"),
                                      "Purchase requisition lines; pr_status OPN, APP, CNV (converted to a PO), CNL. SYNTHETIC."),
    "erp_proc.purchase_order": ([("po_no", "text"), ("po_item", "integer"), ("pr_no", "text"), ("pr_item", "integer"),
                                 ("vendor_name", "text"), ("budget_code", "text"), ("net_value", N2), ("po_status", "text"),
                                 ("doc_date", "date"), ("item_text", "text")], ("po_no", "po_item"),
                                "Purchase order lines; po_status OPEN, PART, RECV, CLSD, CANC. SYNTHETIC."),
    "erp_proc.goods_receipt": ([("gr_doc", "text"), ("po_no", "text"), ("po_item", "integer"), ("gr_value", N2),
                                ("posting_date", "date"), ("reversed_gr_doc", "text")], ("gr_doc",),
                               "Goods receipts and service entries; a reversal carries a negative value and the reversed "
                               "document. SYNTHETIC."),
    "erp_ap.invoice": ([("inv_doc", "text"), ("vendor_ref", "text"), ("vendor_name", "text"), ("po_no", "text"),
                        ("po_item", "integer"), ("inv_value", N2), ("inv_date", "date"), ("gl_journal_id", "text"),
                        ("inv_status", "text")], ("inv_doc",),
                       "Supplier invoices (one line each); inv_status POSTED or REVERSED; po_no empty = invoice without "
                       "purchase order. SYNTHETIC."),
    "hr_core.headcount_monthly": ([("period_key", "text"), ("le_id", "text"), ("bu_id", "text"), ("department", "text"),
                                   ("fte_opening", "numeric(10,2)"), ("hires", "numeric(10,2)"), ("exits", "numeric(10,2)"),
                                   ("transfers_in", "numeric(10,2)"), ("transfers_out", "numeric(10,2)"),
                                   ("fte_closing", "numeric(10,2)"), ("payroll_cost", N2), ("benefits_cost", N2),
                                   ("bonus_accrual", N2), ("bonus_paid", N2)], ("period_key", "le_id", "bu_id", "department"),
                                  "Aggregated headcount and personnel cost per department and month (no individual pay). "
                                  "SYNTHETIC."),
    "hr_core.position": ([("position_id", "text"), ("le_id", "text"), ("bu_id", "text"), ("department", "text"),
                          ("job_title", "text"), ("grade", "text"), ("fte", "numeric(5,2)"), ("pos_status", "text"),
                          ("annual_cost", N2), ("start_date", "date"), ("hr_note", "text")], ("position_id",),
                         "HR-RESTRICTED position register; annual_cost is the position's salary cost incl. benefits. "
                         "pos_status FILLED, OPEN, APPROVED_VAC, FROZEN. SYNTHETIC."),
    "treasury.debt_facility": ([("facility_id", "text"), ("le_id", "text"), ("facility_type", "text"), ("limit_lc", N2),
                                ("drawn_lc", N2), ("rate_pct", "numeric(8,4)"), ("maturity_date", "date"),
                                ("monthly_repayment_lc", N2), ("as_of", "date"), ("lender", "text")], ("facility_id",),
                               "Debt facilities at the cutoff; facility_type TL (term loan) or RCF (revolver). SYNTHETIC."),
    "treasury.fx_rate": ([("rate_date", "date"), ("from_ccy", "text"), ("to_ccy", "text"), ("rate", "numeric(18,6)"),
                          ("source", "text")], ("rate_date", "from_ccy", "to_ccy"),
                         "Month-end FX rates: 1 from_ccy = rate to_ccy. SYNTHETIC unless the source says peg."),
    "market.external_series": ([("series_id", "text"), ("series_name", "text"), ("unit", "text"), ("period_key", "text"),
                                ("value", "numeric(18,6)"), ("published_on", "date"), ("source", "text")],
                               ("series_id", "period_key"), "External monthly series. SYNTHETIC, not real market data."),
    "ops.driver_actual": ([("period_key", "text"), ("le_id", "text"), ("driver_code", "text"), ("value", "numeric(20,6)"),
                           ("unit", "text"), ("source_system", "text")], ("period_key", "le_id", "driver_code"),
                          "Operational and planning driver actuals per entity and month. SYNTHETIC."),
}
FKS: list[tuple[str, tuple[str, ...], str, tuple[str, ...]]] = [
    ("erp_master.legal_entity", ("parent_le_id",), "erp_master.legal_entity", ("le_id",)),
    ("erp_master.business_unit", ("le_id",), "erp_master.legal_entity", ("le_id",)),
    ("erp_master.cost_center", ("bu_id",), "erp_master.business_unit", ("bu_id",)),
    ("erp_master.budget_code", ("cc_id",), "erp_master.cost_center", ("cc_id",)),
    ("erp_master.budget_code", ("acct_id",), "erp_master.gl_account", ("acct_id",)),
    ("erp_gl.journal_line", ("period_key",), "erp_master.fiscal_period", ("period_key",)),
    ("erp_gl.journal_line", ("le_id",), "erp_master.legal_entity", ("le_id",)),
    ("erp_gl.journal_line", ("bu_id",), "erp_master.business_unit", ("bu_id",)),
    ("erp_gl.journal_line", ("cc_id",), "erp_master.cost_center", ("cc_id",)),
    ("erp_gl.journal_line", ("acct_id",), "erp_master.gl_account", ("acct_id",)),
    ("erp_gl.balance_snapshot", ("period_key",), "erp_master.fiscal_period", ("period_key",)),
    ("erp_gl.balance_snapshot", ("le_id",), "erp_master.legal_entity", ("le_id",)),
    ("erp_gl.balance_snapshot", ("acct_id",), "erp_master.gl_account", ("acct_id",)),
    ("erp_proc.purchase_requisition", ("le_id",), "erp_master.legal_entity", ("le_id",)),
    ("erp_proc.purchase_requisition", ("cc_id",), "erp_master.cost_center", ("cc_id",)),
    ("erp_proc.purchase_requisition", ("budget_code",), "erp_master.budget_code", ("budget_code",)),
    ("erp_proc.purchase_order", ("pr_no", "pr_item"), "erp_proc.purchase_requisition", ("pr_no", "pr_item")),
    ("erp_proc.purchase_order", ("budget_code",), "erp_master.budget_code", ("budget_code",)),
    ("erp_proc.goods_receipt", ("po_no", "po_item"), "erp_proc.purchase_order", ("po_no", "po_item")),
    ("erp_proc.goods_receipt", ("reversed_gr_doc",), "erp_proc.goods_receipt", ("gr_doc",)),
    ("erp_ap.invoice", ("po_no", "po_item"), "erp_proc.purchase_order", ("po_no", "po_item")),
    ("hr_core.headcount_monthly", ("period_key",), "erp_master.fiscal_period", ("period_key",)),
    ("hr_core.headcount_monthly", ("le_id",), "erp_master.legal_entity", ("le_id",)),
    ("hr_core.headcount_monthly", ("bu_id",), "erp_master.business_unit", ("bu_id",)),
    ("hr_core.position", ("le_id",), "erp_master.legal_entity", ("le_id",)),
    ("hr_core.position", ("bu_id",), "erp_master.business_unit", ("bu_id",)),
    ("treasury.debt_facility", ("le_id",), "erp_master.legal_entity", ("le_id",)),
    ("market.external_series", ("period_key",), "erp_master.fiscal_period", ("period_key",)),
    ("ops.driver_actual", ("period_key",), "erp_master.fiscal_period", ("period_key",)),
    ("ops.driver_actual", ("le_id",), "erp_master.legal_entity", ("le_id",)),
]


@dataclass
class Table:
    columns: list[tuple[str, str]]
    pk: tuple[str, ...]
    comment: str
    rows: list[tuple] = field(default_factory=list)

    def add(self, *row: Any) -> None:
        assert len(row) == len(self.columns), (self.columns, row)
        self.rows.append(tuple(row))

    def dicts(self) -> list[dict[str, Any]]:
        names = [c for c, _ in self.columns]
        return [dict(zip(names, r)) for r in self.rows]


def new_tables() -> dict[str, Table]:
    return {name: Table(list(cols), pk, comment) for name, (cols, pk, comment) in DDL.items()}


@dataclass
class Company:
    tenant_id: str
    tables: dict[str, Table]
    plan: dict[str, Any]
    opening: dict[str, Any]
    facts: dict[str, Any]


# BS slots every entity carries every month (line, the slot's account is company specific)
BS_SLOTS = (("cash", "cash"), ("ar", "ar"), ("inv", "inventory"), ("ppe", "ppe"), ("oth_a", "other_assets"),
            ("ic_r", "other_assets"), ("ap", "ap"), ("acc", "accrued_payroll"), ("debt", "debt"), ("fac", "facility"),
            ("oth_l", "other_liabilities"), ("ic_p", "other_liabilities"), ("cap", "equity"), ("ret", "equity"))
ASSET_SLOTS = ("cash", "ar", "inv", "ppe", "oth_a", "ic_r")
LIAB_SLOTS = ("ap", "acc", "debt", "fac", "oth_l", "ic_p")


# ============================================================================================ the shared ledger logic
class Ledger:
    """P&L postings (effect on profit: income +, expense -) keyed (period, entity, bu, cc, account)."""

    def __init__(self, line_of: dict[str, str]) -> None:
        self.pl: dict[tuple[str, str, str, str, str], Decimal] = {}
        self.line_of = line_of

    def add(self, p: str, e: str, bu: str, cc: str, acct: str, amount: Any) -> None:
        k = (p, e, bu, cc, acct)
        self.pl[k] = self.pl.get(k, D0) + q(amount)

    def by_line(self, p: str, e: str) -> dict[str, Decimal]:
        out: dict[str, Decimal] = {}
        for (pp, ee, _b, _c, a), v in self.pl.items():
            if pp == p and ee == e:
                ln = self.line_of[a]
                out[ln] = out.get(ln, D0) + v
        return out


def hr_cost_split(total: Decimal, benefits_pct: float, bonus_pct: float) -> tuple[Decimal, Decimal, Decimal]:
    """Personnel expense = payroll + benefits + bonus accrual (benefits and bonus as % of payroll)."""
    payroll = q(total / dec(1 + benefits_pct / 100 + bonus_pct / 100))
    benefits = q(payroll * dec(benefits_pct / 100))
    return payroll, benefits, total - payroll - benefits


def build_hr_rows(t: dict[str, Table], fte: dict[tuple[str, str], dict[str, dict[str, int]]],
                  cost: dict[tuple[str, str], Decimal], dept_meta: dict[tuple[str, str], tuple[str, str]],
                  benefits_pct: float, bonus_pct: float) -> dict[tuple[str, str], tuple[Decimal, Decimal]]:
    """Write hr_core.headcount_monthly from FTE movements and the personnel expense per department and month.
    fte[(bu, dept)][period] = {opening, hires, exits, tin, tout, closing}; cost[(period, dept_key...)] keyed
    (period, bu|dept). Returns (accrual, paid) per (period, entity) for the balance sheet."""
    acc_by_dept: dict[tuple[str, str], Decimal] = {}
    out: dict[tuple[str, str], tuple[Decimal, Decimal]] = {}
    for key in fte:
        first = ACTUAL[0]
        total0 = cost[(first, *key)]
        _p, _b, k0 = hr_cost_split(total0, benefits_pct, bonus_pct)
        acc_by_dept[key] = k0 * 9  # bonus accrued April-December of the year before
    for p in ACTUAL:
        for key, path in fte.items():
            r = path[p]
            ent, _cc = dept_meta[key]
            payroll, benefits, bonus = hr_cost_split(cost[(p, *key)], benefits_pct, bonus_pct)
            paid = acc_by_dept[key] if mnum(p) == 3 else D0
            acc_by_dept[key] = acc_by_dept[key] - paid + bonus
            t["hr_core.headcount_monthly"].add(p, ent, key[0], key[1], dec(r["opening"]), dec(r["hires"]), dec(r["exits"]),
                                               dec(r["tin"]), dec(r["tout"]), dec(r["closing"]), payroll, benefits, bonus, paid)
            a, pd = out.get((p, ent), (D0, D0))
            out[(p, ent)] = (a + bonus, pd + paid)
    return out


def opening_accrual(fte: dict, cost: dict, dept_meta: dict, benefits_pct: float, bonus_pct: float) -> dict[str, Decimal]:
    acc: dict[str, Decimal] = {}
    for key in fte:
        _p, _b, k0 = hr_cost_split(cost[(ACTUAL[0], *key)], benefits_pct, bonus_pct)
        ent = dept_meta[key][0]
        acc[ent] = acc.get(ent, D0) + k0 * 9
    return acc


def roll_forward(cfg: dict[str, Any], led: Ledger, hr_acc: dict[tuple[str, str], tuple[Decimal, Decimal]],
                 open_acc: dict[str, Decimal], parent_cash0: Decimal) -> dict[str, Any]:
    """Month-by-month balance sheets for the actual periods from the P&L, working-capital days, capex, the bonus
    accrual, the facilities, dividends and the cash pool. Adds depreciation, interest and tax (returned, not posted).
    Every month every entity balances to the cent (asserted)."""
    ents, parent = cfg["entities"], cfg["parent"]
    subs = [e for e in ents if e != parent]
    st: dict[str, dict[str, Decimal]] = {}
    first = ACTUAL[0]
    for e in ents:
        o = cfg["open"][e]
        lines = led.by_line(first, e)
        rev, cogs = lines.get("revenue", D0), -lines.get("cogs", D0)
        s = {"cash": q(o["cash"]) if e != parent else parent_cash0, "ar": q(rev * dec(cfg["dso"][(first, e)]) / 31),
             "inv": q(cogs * dec(cfg["dio"][(first, e)]) / 31), "ppe": q(o["ppe"]), "oth_a": q(o["oth_a"]),
             "ic": q(o.get("ic", 0)), "ap": q(cogs * dec(cfg["dpo"][(first, e)]) / 31), "acc": open_acc.get(e, D0),
             "debt": q(cfg["debt0"]) if e == parent else D0, "fac": q(cfg["fac0"]) if e == parent else D0,
             "oth_l": q(o["oth_l"]), "cap": q(o["cap"])}
        st[e] = s
    st[parent]["ic"] = -sum((st[s]["ic"] for s in subs), D0)
    for e in ents:
        s = st[e]
        ic_split(s)
        s["ret"] = sum((s[k] for k in ASSET_SLOTS), D0) - sum((s[k] for k in LIAB_SLOTS), D0) - s["cap"]
    extra: dict[tuple[str, str, str, str, str], Decimal] = {}
    bs: dict[tuple[str, str], dict[str, Decimal]] = {}
    flows: dict[tuple[str, str], dict[str, Decimal]] = {}
    np_q: dict[str, Decimal] = {e: D0 for e in subs}
    for p in ACTUAL:
        dd = days(p)
        pre: dict[str, Decimal] = {}
        for e in ents:
            s = st[e]
            ln = led.by_line(p, e)
            rev, cogs = ln.get("revenue", D0), -ln.get("cogs", D0)
            pers, oth = -ln.get("personnel", D0), -ln.get("other_opex", D0)
            capex = q(cfg["capex"].get((p, e), 0))
            if cfg["dep_mode"] == "rate":
                dep = q((s["ppe"] + capex / 2) * dec(cfg["dep_rate"]) / 12)
            else:
                dep = q(cfg["dep_fixed"][e])
            intr = D0
            if e == parent:
                intr = q(s["debt"] * dec(cfg["debt_rate"]) / 1200) + q(s["fac"] * dec(cfg["fac_rate"]) / 1200)
            pbt = rev - cogs - pers - oth - dep - intr
            tax = q(max(D0, pbt) * dec(cfg["tax_rate"]))
            np_ = pbt - tax
            bu, cc = cfg["dep_cc"][e]
            if dep:
                extra[(p, e, bu, cc, cfg["acct"]["dep"])] = -dep
            if intr:
                extra[(p, e, *cfg["int_cc"], cfg["acct"]["int"])] = -intr
            if tax:
                extra[(p, e, bu, cc, cfg["acct"]["tax"])] = -tax
            ar = q(rev * dec(cfg["dso"][(p, e)]) / dd)
            inv = q(cogs * dec(cfg["dio"][(p, e)]) / dd)
            purchases = inv - s["inv"] + cogs
            ap = q(purchases * dec(cfg["dpo"][(p, e)]) / dd)
            accrual, paid = hr_acc.get((p, e), (D0, D0))
            collections = s["ar"] + rev - ar
            supplier = s["ap"] + purchases - ap
            payroll_paid = pers - accrual + paid
            cfo = collections - supplier - payroll_paid - oth - intr - tax
            cash_pre = s["cash"] + cfo - capex
            f = {"revenue": rev, "net_profit": np_, "depreciation": dep, "interest": intr, "tax": tax, "capex": capex,
                 "cfo": cfo, "collections": collections, "supplier_payments": supplier, "payroll_paid": payroll_paid,
                 "repayment": D0, "facility_move": D0, "dividend_ext": D0, "dividend_up": D0, "sweep": D0}
            s.update({"ar": ar, "inv": inv, "ap": ap, "acc": s["acc"] + accrual - paid, "ppe": s["ppe"] + capex - dep})
            s["ret"] += np_
            if e != parent:
                np_q[e] += np_
            pre[e] = cash_pre
            flows[(p, e)] = f
        # parent: debt service, facility, external dividends
        sp, fp = st[parent], flows[(p, parent)]
        rep = min(q(cfg["repayment"]), sp["debt"])
        move = q(cfg["fac_events"].get(p, 0))
        div = q(cfg["dividends"].get(p, 0))
        pre[parent] += -rep + move - div
        sp["debt"] -= rep
        sp["fac"] += move
        sp["ret"] -= div
        fp.update({"repayment": rep, "facility_move": move, "dividend_ext": div})
        # the cash pool: subsidiaries keep their working balance, the rest sweeps to the parent
        swept = D0
        for e in subs:
            sweep = pre[e] - q(cfg["working_cash"][e])
            st[e]["cash"] = q(cfg["working_cash"][e])
            st[e]["ic"] += sweep
            flows[(p, e)]["sweep"] = -sweep
            swept += sweep
        sp["cash"] = pre[parent] + swept
        sp["ic"] -= swept
        fp["sweep"] = swept
        # quarter ends: subsidiaries upstream their quarter's profit, settled against the cash pool balance
        if mnum(p) in (3, 6, 9, 12):
            for e in subs:
                up = max(D0, np_q[e])
                st[e]["ret"] -= up
                st[e]["ic"] -= up
                sp["ic"] += up
                sp["ret"] += up
                flows[(p, e)]["dividend_up"] = -up
                fp["dividend_up"] += up
                np_q[e] = D0
        assert sum((st[e]["ic"] for e in ents), D0) == 0
        for e in ents:
            s = st[e]
            ic_split(s)
            assets = sum((s[k] for k in ASSET_SLOTS), D0)
            liab_eq = sum((s[k] for k in LIAB_SLOTS), D0) + s["cap"] + s["ret"]
            assert assets == liab_eq, (cfg["tenant"], p, e, assets, liab_eq)
            bs[(p, e)] = dict(s)
    return {"bs": bs, "extra": extra, "flows": flows}


def ic_split(s: dict[str, Decimal]) -> None:
    """A signed cash-pool position shows as a receivable (other assets) or a payable (other liabilities)."""
    s["ic_r"], s["ic_p"] = max(D0, s["ic"]), max(D0, -s["ic"])


def write_ledger(t: dict[str, Table], led: Ledger, ents: dict[str, str], ccy: str, src: str) -> None:
    by_journal: dict[tuple[str, str], int] = {}
    for (p, e, bu, cc, a), v in sorted(led.pl.items(), key=lambda kv: (kv[0][0], ents[kv[0][1]], kv[0][2], kv[0][3], kv[0][4])):
        if p > CUTOFF or not v:
            continue
        j = (p, e)
        by_journal[j] = by_journal.get(j, 0) + 1
        t["erp_gl.journal_line"].add(f"JE-{ents[e]}-{p}", by_journal[j], p, p_end(p), e, bu, cc, a, -v, ccy, src)


def write_bs(t: dict[str, Table], bs: dict, ents: dict[str, str], slot_acct: dict[str, str], acct_code: dict[str, str],
             side: dict[str, str], ccy: str, src: str) -> None:
    for (p, e), s in sorted(bs.items(), key=lambda kv: (kv[0][0], ents[kv[0][1]])):
        for slot, _line in BS_SLOTS:
            a = slot_acct[slot]
            dc = s[slot] if side[a] == "D" else -s[slot]
            t["erp_gl.balance_snapshot"].add(f"BS-{ents[e]}-{p}-{acct_code[a]}", p, e, a, dc, ccy, src)


def write_calendar(t: dict[str, Table]) -> None:
    for p in PERIODS:
        status = "C" if p <= CUTOFF else ("O" if p == "2026-11" else "F")
        closed = datetime.combine(p_end(p) + timedelta(days=5), datetime.min.time(), timezone.utc).replace(hour=17) \
            if status == "C" else None
        t["erp_master.fiscal_period"].add(p, p_start(p), p_end(p), int(p[:4]), status, closed)


# ------------------------------------------------------------------------------------------------ procurement chains
class Procurement:
    """PR -> PO -> GR -> invoice chains; PO and PR statuses follow from the documents unless set explicitly."""

    def __init__(self, t: dict[str, Table], prefix: str, ent_code: dict[str, str], code_meta: dict[str, tuple[str, str, str]]):
        self.t, self.prefix, self.ent_code, self.code_meta = t, prefix, ent_code, code_meta
        self.n = {"pr": 0, "po": 0, "gr": 0, "inv": 0}
        self.prs: dict[str, dict[str, Any]] = {}
        self.pos: dict[str, dict[str, Any]] = {}
        self.grs: list[dict[str, Any]] = []
        self.invs: list[dict[str, Any]] = []
        self.invoiced_cell: dict[tuple[str, str, str], Decimal] = {}

    def _id(self, kind: str, start: int) -> str:
        self.n[kind] += 1
        return f"{self.prefix}{kind.upper()}-{start + self.n[kind]}"

    def pr(self, code: str, amount: Any, created: date, requester: str, text: str, status: str | None = None) -> str:
        pr_no = self._id("pr", 10000)
        ent, cc, _a = self.code_meta[code]
        self.prs[pr_no] = {"pr_no": pr_no, "le": ent, "cc": cc, "code": code, "amount": q(amount), "status": status,
                           "created": created, "requester": requester, "text": text, "po": None}
        return pr_no

    def po(self, pr_no: str, supplier: str, created: date, text: str, *, po_no: str | None = None,
           amount: Any = None, status: str | None = None) -> str:
        pr = self.prs[pr_no]
        po_no = po_no or self._id("po", 5000)
        pr["po"] = po_no
        self.pos[po_no] = {"po_no": po_no, "pr_no": pr_no, "supplier": supplier, "code": pr["code"],
                           "amount": q(amount if amount is not None else pr["amount"]), "status": status,
                           "created": created, "text": text, "gr": D0, "inv": D0}
        return po_no

    def gr(self, po_no: str, amount: Any, posted: date, reversal_of: str | None = None) -> str:
        gr = self._id("gr", 700000)
        self.grs.append({"gr": gr, "po": po_no, "amount": q(amount), "on": posted, "rev": reversal_of})
        self.pos[po_no]["gr"] += q(amount)
        return gr

    def invoice(self, po_no: str | None, amount: Any, inv_date: date, *, vendor: str | None = None, ref: str | None = None,
                status: str = "POSTED", entity: str | None = None, cell: tuple[str, str] | None = None) -> str:
        inv = self._id("inv", 900000)
        if po_no:
            po = self.pos[po_no]
            ent, cc, acct = self.code_meta[po["code"]]
            vendor = vendor or po["supplier"]
            if status == "POSTED":
                po["inv"] += q(amount)
        else:
            assert entity and cell
            ent, (cc, acct) = entity, cell
        p = inv_date.isoformat()[:7]
        assert p <= CUTOFF
        if status == "POSTED":
            self.invoiced_cell[(p, cc, acct)] = self.invoiced_cell.get((p, cc, acct), D0) + q(amount)
        self.invs.append({"inv": inv, "ref": ref or f"VR-{inv[-6:]}", "vendor": vendor, "po": po_no, "amount": q(amount),
                          "date": inv_date, "journal": f"JE-{self.ent_code[ent]}-{p}", "status": status})
        return inv

    def write(self) -> None:
        t = self.t
        for pr in self.prs.values():
            st = "CNV" if pr["po"] else (pr["status"] or "APP")
            t["erp_proc.purchase_requisition"].add(pr["pr_no"], 1, pr["le"], pr["cc"], pr["code"], pr["amount"], st,
                                                   pr["created"], pr["requester"], pr["text"])
        for po in self.pos.values():
            if po["status"]:
                st = po["status"]
            elif po["gr"] <= 0:
                st = "OPEN"
            elif po["gr"] < po["amount"]:
                st = "PART"
            elif po["inv"] >= po["amount"]:
                st = "CLSD"
            else:
                st = "RECV"
            t["erp_proc.purchase_order"].add(po["po_no"], 1, po["pr_no"], 1, po["supplier"], po["code"], po["amount"], st,
                                             po["created"], po["text"])
        for g in self.grs:
            t["erp_proc.goods_receipt"].add(g["gr"], g["po"], 1, g["amount"], g["on"], g["rev"])
        for i in self.invs:
            t["erp_ap.invoice"].add(i["inv"], i["ref"], i["vendor"], i["po"], 1 if i["po"] else None, i["amount"], i["date"],
                                    i["journal"], i["status"])

    def open_commitment(self, code: str) -> Decimal:
        """PO amount not yet invoiced, for live POs on a budget code (never negative)."""
        tot = D0
        for po in self.pos.values():
            if po["code"] == code and po["status"] != "CANC":
                tot += max(D0, po["amount"] - po["inv"])
        return tot


def synth_chains(proc: Procurement, codes: list[str], gl: Ledger, r: random.Random, suppliers: list[str],
                 requesters: dict[str, str], unit: int, n_range: tuple[int, int]) -> None:
    """Ordinary chains across 2026 on the given budget codes, sized from the month's actual cost so an invoice never
    exceeds what the ledger booked on its cost centre and account."""
    months = [p for p in P26 if p <= CUTOFF]
    for code in codes:
        ent, cc, acct = proc.code_meta[code]
        for k in range(r.randint(*n_range)):
            p = months[r.randrange(len(months))]
            gl_amt = abs(sum((v for (pp, _e, _b, c, a), v in gl.pl.items() if pp == p and c == cc and a == acct), D0))
            room = gl_amt * Decimal("0.6") - proc.invoiced_cell.get((p, cc, acct), D0)
            amount = q(round(float(gl_amt) * r.uniform(0.03, 0.18) / unit) * unit)
            if amount <= 0 or amount > room:
                continue
            created = on(p, r.randint(1, 6))
            pr_no = proc.pr(code, amount, created, requesters[cc], f"{code} purchase {k + 1}")
            fate = r.random() if p >= "2026-09" else 0.0
            if fate > 0.85:   # PR still waiting for approval or conversion
                proc.prs[pr_no]["status"] = "OPN" if fate > 0.93 else "APP"
                continue
            po_no = proc.po(pr_no, suppliers[r.randrange(len(suppliers))], created + timedelta(days=r.randint(1, 4)),
                            f"{code} order {k + 1}")
            if fate > 0.75:   # ordered, nothing received yet
                continue
            gr_on = on(p, r.randint(12, 18))
            proc.gr(po_no, amount, gr_on)
            if fate > 0.65:   # received, not invoiced yet
                continue
            proc.invoice(po_no, amount, on(p, r.randint(20, 27)))


# ===================================================================================================== CEDARLINE
# --- seed.py (mock-up): company, people, units, policies, budget lines YTD Oct 2026 (EUR k), submissions, capex
CDL_PEOPLE = [  # seed PEOPLE (name, title) -> roles and scope for the FP&A module; + synthetic people for unseated roles
    ("daan.kuipers@cedarline.example", "Daan Kuipers", "FP&A lead", ["head_fpa", "fpa_publisher"], [{"kind": "all"}], "seed p-daan"),
    ("iris.vermeulen@cedarline.example", "Iris Vermeulen", "CFO", ["cfo"], [{"kind": "all"}], "seed p-iris"),
    ("sara.elidrissi@cedarline.example", "Sara El Idrissi", "Budget owner, Distribution", ["budget_owner"],
     [{"kind": "bu", "id": "u-dist"}], "seed p-sara"),
    ("tom.bakker@cedarline.example", "Tom Bakker", "Controller", ["financial_controller", "budget_owner"], [{"kind": "all"}],
     "seed p-tom (also owns the Shared services submission)"),
    ("lina.haddad@cedarline.example", "Lina Haddad", "HR business partner", ["hr_partner"], [{"kind": "all"}], "seed p-lina"),
    ("ruben.dewit@cedarline.example", "Ruben de Wit", "Project owner, Manufacturing", ["project_owner", "budget_owner"],
     [{"kind": "bu", "id": "u-mfg"}, {"kind": "bu", "id": "u-dist"}], "seed p-ruben (owns Distribution centre automation)"),
    ("mei.tan@cedarline.example", "Mei Tan", "FP&A analyst", ["fpa_analyst", "budget_owner"], [{"kind": "all"}],
     "seed p-mei (also owns the Services submission)"),
    ("jonas.peeters@cedarline.example", "Jonas Peeters", "Budget owner, Retail", ["budget_owner"], [{"kind": "bu", "id": "u-ret"}],
     "seed p-jonas"),
    ("noor.benali@cedarline.example", "Noor Benali", "Investment committee", ["investment_committee"], [{"kind": "all"}], "seed p-noor"),
    ("femke.dejong@cedarline.example", "Femke de Jong", "Data steward, finance data", ["data_steward"], [{"kind": "all"}], "synthetic"),
    ("bram.visser@cedarline.example", "Bram Visser", "Treasury manager", ["treasury"], [{"kind": "all"}], "synthetic"),
    ("elif.yilmaz@cedarline.example", "Elif Yilmaz", "Strategy analyst", ["strategy_analyst"], [{"kind": "all"}], "synthetic"),
    ("joost.hermans@cedarline.example", "Joost Hermans", "Internal auditor (read only)", ["auditor"], [{"kind": "all"}], "synthetic"),
]
REV_LINE = {"u-mfg": "bl-mfg-rev", "u-dist": "bl-dist-rev", "u-ret": "bl-ret-rev", "u-svc": "bl-svc-rev"}
CDL_ENTITIES = [  # synthetic legal structure around the seed units
    ("cdl-hq", "CDL01", "Cedarline Group B.V.", None, "Manufacturing & group services", "NL"),
    ("cdl-dis", "CDL02", "Cedarline Distribution B.V.", "cdl-hq", "Distribution & logistics", "NL"),
    ("cdl-ret", "CDL03", "Cedarline Retail N.V.", "cdl-hq", "Retail", "BE"),
    ("cdl-svc", "CDL04", "Cedarline Services B.V.", "cdl-hq", "Services", "NL"),
]
CDL_UNITS = [  # seed UNITS (ids kept) -> entity, owner (seed submission owners)
    ("u-mfg", "cdl-hq", "MFG", "Manufacturing", "ruben.dewit@cedarline.example"),
    ("u-dist", "cdl-dis", "DIS", "Distribution", "sara.elidrissi@cedarline.example"),
    ("u-ret", "cdl-ret", "RET", "Retail", "jonas.peeters@cedarline.example"),
    ("u-svc", "cdl-svc", "SVC", "Services", "mei.tan@cedarline.example"),
    ("u-shs", "cdl-hq", "SHS", "Shared services", "tom.bakker@cedarline.example"),
]
CDL_CCS = [
    ("cc-mfg-prd", "u-mfg", "MFG-PRD", "Production"), ("cc-mfg-mnt", "u-mfg", "MFG-MNT", "Maintenance"),
    ("cc-dis-trn", "u-dist", "DIS-TRN", "Transport"), ("cc-dis-whs", "u-dist", "DIS-WHS", "Warehouse"),
    ("cc-ret-str", "u-ret", "RET-STR", "Stores"), ("cc-ret-mkt", "u-ret", "RET-MKT", "Marketing"),
    ("cc-svc-fld", "u-svc", "SVC-FLD", "Field service"),
    ("cc-shs-fin", "u-shs", "SHS-FIN", "Finance & HR"), ("cc-shs-it", "u-shs", "SHS-IT", "IT"),
]
CDL_ACCOUNTS = [
    ("gl-8000", "8000", "Revenue", "PL", "revenue", "C"),
    ("gl-7000", "7000", "Cost of goods sold - materials", "PL", "cogs", "D"),
    ("gl-7100", "7100", "Cost of goods for resale", "PL", "cogs", "D"),
    ("gl-7200", "7200", "Fuel and freight", "PL", "cogs", "D"),
    ("gl-7300", "7300", "Subcontracted transport", "PL", "cogs", "D"),
    ("gl-7400", "7400", "Parts and subcontractors", "PL", "cogs", "D"),
    ("gl-4000", "4000", "Personnel costs", "PL", "personnel", "D"),
    ("gl-4500", "4500", "Marketing", "PL", "other_opex", "D"),
    ("gl-4600", "4600", "IT and licences", "PL", "other_opex", "D"),
    ("gl-4700", "4700", "Rent and utilities", "PL", "other_opex", "D"),
    ("gl-4800", "4800", "Other operating costs", "PL", "other_opex", "D"),
    ("gl-4900", "4900", "Depreciation", "PL", "depreciation", "D"),
    ("gl-9000", "9000", "Interest expense", "PL", "interest", "D"),
    ("gl-9500", "9500", "Corporate income tax", "PL", "tax", "D"),
    ("gl-1000", "1000", "Cash at bank", "BS", "cash", "D"),
    ("gl-1300", "1300", "Trade receivables", "BS", "ar", "D"),
    ("gl-3000", "3000", "Inventories", "BS", "inventory", "D"),
    ("gl-0200", "0200", "Property, plant and equipment", "BS", "ppe", "D"),
    ("gl-1400", "1400", "Other receivables, prepayments and goodwill", "BS", "other_assets", "D"),
    ("gl-1450", "1450", "Intercompany cash pool receivable", "BS", "other_assets", "D"),
    ("gl-1600", "1600", "Trade payables", "BS", "ap", "C"),
    ("gl-1700", "1700", "Accrued payroll and bonus", "BS", "accrued_payroll", "C"),
    ("gl-0700", "0700", "Term loan", "BS", "debt", "C"),
    ("gl-0710", "0710", "Revolving credit facility", "BS", "facility", "C"),
    ("gl-1800", "1800", "Other liabilities and provisions", "BS", "other_liabilities", "C"),
    ("gl-1850", "1850", "Intercompany cash pool payable", "BS", "other_liabilities", "C"),
    ("gl-0500", "0500", "Share capital", "BS", "equity", "C"),
    ("gl-0510", "0510", "Retained earnings incl. result for the year", "BS", "equity", "C"),
]
CDL_SLOT_ACCT = {"cash": "gl-1000", "ar": "gl-1300", "inv": "gl-3000", "ppe": "gl-0200", "oth_a": "gl-1400", "ic_r": "gl-1450",
                 "ap": "gl-1600", "acc": "gl-1700", "debt": "gl-0700", "fac": "gl-0710", "oth_l": "gl-1800", "ic_p": "gl-1850",
                 "cap": "gl-0500", "ret": "gl-0510"}
# seed.py budget_line: (id, unit, account, budget YTD, actual YTD, prior-year YTD) in EUR k, Jan-Oct 2026; + cost centre
CDL_SEED_LINES = [
    ("bl-mfg-rev", "u-mfg", "gl-8000", 42000, 39750, 39800, "cc-mfg-prd"),
    ("bl-mfg-cogs", "u-mfg", "gl-7000", -27300, -26900, -26100, "cc-mfg-prd"),
    ("bl-mfg-pers", "u-mfg", "gl-4000", -6200, -6310, -5900, None),
    ("bl-dist-rev", "u-dist", "gl-8000", 18500, 17020, 17600, "cc-dis-trn"),
    ("bl-dist-pers", "u-dist", "gl-4000", -4100, -4480, -3950, None),
    ("bl-dist-fuel", "u-dist", "gl-7200", -3600, -3990, -3420, "cc-dis-trn"),
    ("bl-ret-rev", "u-ret", "gl-8000", 23400, 23880, 22100, "cc-ret-str"),
    ("bl-ret-pers", "u-ret", "gl-4000", -5300, -5260, -5050, None),
    ("bl-ret-mkt", "u-ret", "gl-4500", -1400, -1510, -1300, "cc-ret-mkt"),
    ("bl-svc-rev", "u-svc", "gl-8000", 9600, 9420, 9100, "cc-svc-fld"),
    ("bl-svc-pers", "u-svc", "gl-4000", -3900, -3870, -3700, None),
    ("bl-shs-it", "u-shs", "gl-4600", -2100, -2240, -1980, "cc-shs-it"),
    ("bl-shs-pers", "u-shs", "gl-4000", -3300, -3290, -3150, None),
]
# synthetic lines: seed_performance.unit_profile.cost (actual YTD) minus the seed lines above, split by account
CDL_SYNTH_LINES = [  # id, unit, account, actual YTD Oct 2026 EUR k, cost centre
    ("sx-mfg-oth", "u-mfg", "gl-4800", -180, "cc-mfg-mnt"),
    ("sx-dist-sub", "u-dist", "gl-7300", -4200, "cc-dis-trn"),
    ("sx-dist-rent", "u-dist", "gl-4700", -2850, "cc-dis-whs"),
    ("sx-ret-goods", "u-ret", "gl-7100", -12600, "cc-ret-str"),
    ("sx-ret-rent", "u-ret", "gl-4700", -1400, "cc-ret-str"),
    ("sx-svc-parts", "u-svc", "gl-7400", -2700, "cc-svc-fld"),
    ("sx-svc-oth", "u-svc", "gl-4800", -1220, "cc-svc-fld"),
]
# seed_budget.py spreading (WEIGHTS, NOISE) for 2026; the 2025 noise is synthetic
W12 = [0.08, 0.08, 0.085, 0.085, 0.085, 0.08, 0.075, 0.075, 0.085, 0.085, 0.09, 0.095]
N26 = [0.02, -0.03, 0.01, 0.0, 0.025, -0.01, -0.02, 0.015, 0.0, -0.01]
N25 = [0.015, -0.02, 0.005, 0.01, 0.02, -0.015, -0.01, 0.01, 0.005, -0.015, 0.01, -0.005]
# departments: (unit, department, cost centre, entity, open Jan 2025, open Jan 2026, close Oct 2026, exits 2025, hires
# 2026, exits 2026). 2026: seed wf_movement (597 -> 591: 21 hires, 27 leavers incl. 9 drivers, 3 transfers in/out) and
# seed position (filled FTE per role at the October close); 2025 synthetic.
CDL_DEPTS = [
    ("u-mfg", "Production", "cc-mfg-prd", "cdl-hq", 147, 150, 148, 7, 5, 6),
    ("u-dist", "Transport", "cc-dis-trn", "cdl-dis", 98, 101, 96, 11, 4, 9),
    ("u-dist", "Warehouse", "cc-dis-whs", "cdl-dis", 60, 61, 61, 5, 0, 0),
    ("u-ret", "Stores", "cc-ret-str", "cdl-ret", 176, 181, 182, 12, 8, 8),
    ("u-svc", "Field service", "cc-svc-fld", "cdl-svc", 56, 58, 58, 3, 2, 3),
    ("u-shs", "Finance & HR", "cc-shs-fin", "cdl-hq", 45, 46, 46, 2, 2, 1),
]
CDL_TRANSFERS = [("2025-04", "Warehouse", "Transport"), ("2025-09", "Production", "Warehouse"),
                 ("2026-03", "Production", "Stores"), ("2026-06", "Production", "Field service"),
                 ("2026-08", "Finance & HR", "Production")]
CDL_BENEFITS_PCT, CDL_BONUS_PCT = 28.0, 4.0
# revenue drivers per entity: volume unit, price unit, 2025 actual price, 2026 budget price, 2026 actual price,
# FY2027 draft 3 (seed seed_budget.unit_driver bv-draft3: volume k/yr, price EUR) and seed driver bounds (k per year)
CDL_REV = {
    "cdl-hq": ("u-mfg", "units", 482.0, 492.0, 489.5, 101.0, 496.0, (92.0, 108.0), (470.0, 520.0)),
    "cdl-dis": ("u-dist", "deliveries", 497.0, 502.0, 488.0, 43.0, 488.4, (40.0, 47.0), (470.0, 520.0)),
    "cdl-ret": ("u-ret", "baskets", 489.0, 498.0, 495.0, 58.5, 507.7, (54.0, 62.0), (460.0, 540.0)),
    "cdl-svc": ("u-svc", "service hours", 494.0, 504.0, 500.0, 23.0, 500.0, (21.0, 25.0), (470.0, 530.0)),
}
CDL_WC = {  # dso, dio, dpo (days) per entity, 2026 level; 2025 slightly slower collections. Synthetic around seed DSO 52-55.
    "cdl-hq": (58.0, 55.0, 48.0), "cdl-dis": (52.0, 8.0, 35.0), "cdl-ret": (20.0, 45.0, 50.0), "cdl-svc": (60.0, 25.0, 30.0)}
CDL_OPEN = {  # Dec 2024 balances, EUR (synthetic); cash of the parent is calibrated
    "cdl-hq": {"ppe": 38_000_000, "oth_a": 6_000_000, "oth_l": 2_600_000, "cap": 10_000_000, "cash": 0},
    "cdl-dis": {"ppe": 9_000_000, "oth_a": 600_000, "oth_l": 800_000, "cap": 1_000_000, "cash": 1_500_000, "ic": -3_000_000},
    "cdl-ret": {"ppe": 5_500_000, "oth_a": 450_000, "oth_l": 900_000, "cap": 1_500_000, "cash": 2_500_000, "ic": -1_500_000},
    "cdl-svc": {"ppe": 1_500_000, "oth_a": 250_000, "oth_l": 300_000, "cap": 500_000, "cash": 1_000_000, "ic": -500_000},
}
CDL_SUPPLIERS = ["Polderline Fuel Services (fictional)", "Kempen Steel Trading (fictional)", "Harbourview Media (fictional)",
                 "Lindenhof Facility Services (fictional)", "Brightgate Software (fictional)", "Delta Haulage Partners (fictional)",
                 "Oostmark Parts (fictional)", "Ravelijn Cleaning (fictional)", "Vlaanderen Packaging (fictional)"]


def cdl_spread(bud: int, act: int, noise: list[float]) -> tuple[list[int], list[int]]:
    """seed_budget.rows(): monthly budget (12) and actual (10) from YTD Oct figures, EUR k."""
    fy = bud / 0.815
    months_b = [round(fy * w) for w in W12]
    raw = [act * W12[i] / 0.815 * (1 + noise[i]) for i in range(10)]
    scale = act / sum(raw)
    months_a = [round(x * scale) for x in raw]
    months_a[-1] += act - sum(months_a)
    months_b[9] += bud - sum(months_b[:10])
    return months_b, months_a


def cdl_monthly_lines() -> dict[str, dict[str, Any]]:
    """Per line: monthly actual 2025 + Jan-Oct 2026 and monthly budget 2026, EUR (integers of EUR k x 1000)."""
    out = {}
    lines = [(lid, u, a, b, ac, pr, cc) for lid, u, a, b, ac, pr, cc in CDL_SEED_LINES]
    lines += [(lid, u, a, round(ac * 0.985), ac, round(ac * 0.95), cc) for lid, u, a, ac, cc in CDL_SYNTH_LINES]
    for lid, u, a, bud, act, prior, cc in lines:
        mb, ma = cdl_spread(bud, act, N26)
        _pb, pa = cdl_spread(prior, prior, N25)
        pa += [round(prior / 0.815 * W12[10] * (1 + N25[10])), round(prior / 0.815 * W12[11] * (1 + N25[11]))]
        act_m = dict(zip(ACTUAL[:12], pa)) | dict(zip(ACTUAL[12:], ma))
        out[lid] = {"bu": u, "acct": a, "cc": cc, "budget": dict(zip(P26, mb)), "actual": act_m,
                    "seed": lid.startswith("bl-")}
    return out


def cdl_fte_paths(r: random.Random) -> dict[tuple[str, str], dict[str, dict[str, int]]]:
    paths: dict[tuple[str, str], dict[str, dict[str, int]]] = {}
    events: dict[tuple[str, str], dict[str, dict[str, int]]] = {}
    for bu, dept, _cc, _e, o25, o26, c26, x25, h26, x26 in CDL_DEPTS:
        key = (bu, dept)
        ev = {p: {"hires": 0, "exits": 0, "tin": 0, "tout": 0} for p in ACTUAL}
        for p, frm, to in CDL_TRANSFERS:
            if frm == dept:
                ev[p]["tout"] += 1
            if to == dept:
                ev[p]["tin"] += 1
        tin25 = sum(ev[p]["tin"] for p in ACTUAL[:12])
        tout25 = sum(ev[p]["tout"] for p in ACTUAL[:12])
        h25 = o26 - o25 + x25 - tin25 + tout25
        tin26 = sum(ev[p]["tin"] for p in ACTUAL[12:])
        tout26 = sum(ev[p]["tout"] for p in ACTUAL[12:])
        assert o26 + h26 - x26 + tin26 - tout26 == c26, dept
        for n, kind, months in ((h25, "hires", ACTUAL[:12]), (x25, "exits", ACTUAL[:12]), (h26, "hires", ACTUAL[12:]),
                                (x26, "exits", ACTUAL[12:])):
            for _ in range(n):
                ev[months[r.randrange(len(months))]][kind] += 1
        events[key] = ev
        cur = o25
        path = {}
        for p in ACTUAL:
            e = ev[p]
            close = cur + e["hires"] - e["exits"] + e["tin"] - e["tout"]
            assert close >= 0
            path[p] = {"opening": cur, **e, "closing": close}
            cur = close
        assert path["2025-12"]["closing"] == o26 and path[CUTOFF]["closing"] == c26, dept
        paths[key] = path
    return paths


def build_cedarline() -> Company:
    tenant, ccy, src = "cedarline_group", "EUR", "CEDARLINE_ERP (synthetic)"
    t = new_tables()
    ent_code = {e[0]: e[1] for e in CDL_ENTITIES}
    bu_ent = {u[0]: u[1] for u in CDL_UNITS}
    acct_line = {a[0]: a[4] for a in CDL_ACCOUNTS}
    acct_code = {a[0]: a[1] for a in CDL_ACCOUNTS}
    side = {a[0]: a[5] for a in CDL_ACCOUNTS}
    owner = {u[0]: u[4] for u in CDL_UNITS}
    t["erp_master.company"].add("CDL", "Cedarline Group", "EUR", "thousands", 1,
                                "Industrial manufacturing, distribution, retail and services", "group", LABEL)
    for e in CDL_ENTITIES:
        t["erp_master.legal_entity"].add(e[0], e[1], e[2], "EUR", e[3], e[4], e[5])
    for u in CDL_UNITS:
        t["erp_master.business_unit"].add(*u[:4], u[4])
    for c in CDL_CCS:
        t["erp_master.cost_center"].add(*c)
    for a in CDL_ACCOUNTS:
        t["erp_master.gl_account"].add(*a)
    write_calendar(t)

    # ---- P&L actuals from the seed lines (monthly spread exactly as seed_budget.py) ---------------------------------
    led = Ledger(acct_line)
    lines = cdl_monthly_lines()
    fte = cdl_fte_paths(rng(tenant, "fte"))
    dept_meta = {(d[0], d[1]): (d[3], d[2]) for d in CDL_DEPTS}
    cost: dict[tuple[str, str, str], Decimal] = {}
    for lid, ln in lines.items():
        bu = ln["bu"]
        for p, v in ln["actual"].items():
            amt = Decimal(v) * 1000
            if ln["cc"]:
                led.add(p, bu_ent[bu], bu, ln["cc"], ln["acct"], amt)
            else:  # personnel: split over the unit's departments by average FTE
                keys = [k for k in fte if k[0] == bu]
                parts = split(amt, [(fte[k][p]["opening"] + fte[k][p]["closing"]) / 2 for k in keys])
                for k, part in zip(keys, parts):
                    led.add(p, bu_ent[bu], bu, dept_meta[k][1], ln["acct"], part)
                    cost[(p, *k)] = -part
    hr_acc = build_hr_rows(t, fte, cost, dept_meta, CDL_BENEFITS_PCT, CDL_BONUS_PCT)
    open_acc = opening_accrual(fte, cost, dept_meta, CDL_BENEFITS_PCT, CDL_BONUS_PCT)

    # ---- revenue drivers: volume x price = revenue to the cent ----------------------------------------------------
    r = rng(tenant, "drivers")
    rev_by = {(p, e): sum((v for (pp, ee, _b, _c, a), v in led.pl.items() if pp == p and ee == e and acct_line[a] == "revenue"), D0)
              for p in ACTUAL for e in CDL_REV}
    vol_act: dict[tuple[str, str], Decimal] = {}
    price_act: dict[tuple[str, str], Decimal] = {}
    for e, (bu, unit, p25, _pb, p26, *_x) in CDL_REV.items():
        for p in ACTUAL:
            rev = rev_by[(p, e)]
            target = (p25 if p < "2026" else p26) * (1 + r.uniform(-0.004, 0.004))
            vol = int((rev / dec(target)).to_integral_value(ROUND_HALF_UP))
            price = (rev / vol).quantize(Decimal("0.000001"), ROUND_HALF_UP)
            assert q(vol * price) == rev, (e, p)
            vol_act[(p, e)], price_act[(p, e)] = Decimal(vol), price
            t["ops.driver_actual"].add(p, e, "volume", Decimal(vol), f"{unit}/month", "CRM (synthetic)")
            t["ops.driver_actual"].add(p, e, "price", price, f"EUR/{unit.rstrip('s')}", "CRM (synthetic)")
    wc = {}
    for e, (dso, dio, dpo) in CDL_WC.items():
        for i, p in enumerate(ACTUAL):
            slow = 3.0 if p < "2026" else 0.0  # seed driver dr-dso: 55 days prior, 52 planned
            wc[(p, e)] = (round(dso + slow + r.uniform(-1.5, 1.5), 1), round(dio + r.uniform(-2.0, 2.0), 1),
                          round(dpo + r.uniform(-2.0, 2.0), 1))
            for code, v in zip(("dso_days", "dio_days", "dpo_days"), wc[(p, e)]):
                t["ops.driver_actual"].add(p, e, code, dec(v), "days", "ERP AR/AP ageing (synthetic)")
    diesel = {}
    for i, p in enumerate(ACTUAL):  # seed driver dr-fuel: 1.48 budget rate, 1.62 forward; above budget since July 2026
        base = 1.47 if p < "2026-07" else 1.58 + 0.01 * (i - 18)
        diesel[p] = round(base + r.uniform(-0.015, 0.015), 3) if p != CUTOFF else 1.62
        t["ops.driver_actual"].add(p, "cdl-dis", "diesel_price", dec(diesel[p]), "EUR/litre", "Fuel card statements (synthetic)")

    # ---- capex actuals (seed cx_quarter actuals per project, spread over the quarter's months) + sustaining capex
    capex: dict[tuple[str, str], Decimal] = {}
    proj_q = {("cdl-dis", "cx-dc"): [0, 0, 380, 520], ("cdl-hq", "cx-line"): [240, 700, 620, 160],
              ("cdl-ret", "cx-store"): [0, 0, 0, 120], ("cdl-hq", "cx-erp"): [180, 240, 160, 0]}
    for (e, _cx), qs in proj_q.items():
        for qi, amt in enumerate(qs):
            months = [p for p in P26[qi * 3: qi * 3 + 3] if p <= CUTOFF]
            for p, part in zip(months, split(Decimal(amt) * 1000, [1.0] * len(months))):
                capex[(p, e)] = capex.get((p, e), D0) + part
    capex[("2025-06", "cdl-hq")] = Decimal(300_000)  # seed cx_flow: line retrofit 2025 capex 300
    sustaining = {"cdl-hq": 95_000, "cdl-dis": 40_000, "cdl-ret": 30_000, "cdl-svc": 15_000}
    for e, base in sustaining.items():
        for p in ACTUAL:
            capex[(p, e)] = capex.get((p, e), D0) + q(base * (1 + r.uniform(-0.25, 0.25)))

    # ---- balance sheets -----------------------------------------------------------------------------------------
    cfg = {"tenant": tenant, "entities": [e[0] for e in CDL_ENTITIES], "parent": "cdl-hq", "open": CDL_OPEN,
           "dso": {k: v[0] for k, v in wc.items()}, "dio": {k: v[1] for k, v in wc.items()}, "dpo": {k: v[2] for k, v in wc.items()},
           "capex": capex, "dep_mode": "rate", "dep_rate": 0.08, "tax_rate": 0.25,
           "debt0": 40_000_000, "debt_rate": 4.2, "repayment": Decimal("133333.33"),
           "fac0": 2_000_000, "fac_rate": 4.7, "fac_events": {"2025-06": -2_000_000},
           "dividends": {"2025-05": 1_000_000, "2026-05": 1_000_000},
           "working_cash": {"cdl-dis": 1_500_000, "cdl-ret": 2_500_000, "cdl-svc": 1_000_000},
           "acct": {"dep": "gl-4900", "int": "gl-9000", "tax": "gl-9500"},
           "dep_cc": {"cdl-hq": ("u-mfg", "cc-mfg-prd"), "cdl-dis": ("u-dist", "cc-dis-whs"), "cdl-ret": ("u-ret", "cc-ret-str"),
                      "cdl-svc": ("u-svc", "cc-svc-fld")},
           "int_cc": ("u-shs", "cc-shs-fin")}
    trial = roll_forward(cfg, led, hr_acc, open_acc, D0)
    target_cash = Decimal("21750000.00")  # group cash at the cutoff (synthetic; seed minimum cash 18,000 k)
    gap = target_cash - sum((trial["bs"][(CUTOFF, e)]["cash"] for e in cfg["entities"]), D0)
    rf = roll_forward(cfg, led, hr_acc, open_acc, gap)
    for k, v in rf["extra"].items():
        led.add(*k, v)
    write_ledger(t, led, ent_code, ccy, src)
    write_bs(t, rf["bs"], ent_code, CDL_SLOT_ACCT, acct_code, side, ccy, src)

    # ---- treasury, fx, external series --------------------------------------------------------------------------
    term = rf["bs"][(CUTOFF, "cdl-hq")]["debt"]
    t["treasury.debt_facility"].add("TL-CDL-2023", "cdl-hq", "TL", Decimal(40_000_000), term, dec(4.2), date(2030, 12, 31),
                                    Decimal("133333.33"), p_end(CUTOFF), "Bank syndicate (fictional)")
    t["treasury.debt_facility"].add("RCF-CDL-2024", "cdl-hq", "RCF", Decimal(2_500_000), rf["bs"][(CUTOFF, "cdl-hq")]["fac"],
                                    dec(4.7), date(2029, 6, 30), D0, p_end(CUTOFF), "Bank syndicate (fictional)")
    fx_path = [1.04, 1.04, 1.08, 1.12, 1.13, 1.15, 1.17, 1.16, 1.17, 1.16, 1.16, 1.17,
               1.16, 1.15, 1.13, 1.12, 1.11, 1.10, 1.09, 1.09, 1.08, 1.08]
    for p, v in zip(ACTUAL, fx_path):  # seed rate_vintage: EUR/USD 1.08 at 30 Sep 2026
        t["treasury.fx_rate"].add(p_end(p), "EUR", "USD", dec(v), "SYNTHETIC month-end rate, not ECB reference data")
    cpi, euribor = 100.0, [2.8, 2.6, 2.5, 2.3, 2.1, 2.0, 2.0, 2.0, 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 3.0, 3.1, 3.1, 3.2, 3.2]
    for i, p in enumerate(ACTUAL):
        cpi = cpi * (1 + 0.0019 + (0.0006 if mnum(p) in (3, 4, 9, 10) else 0.0)) if i else 100.0
        pub = on(PERIODS[PERIODS.index(p) + 1], 10)
        t["market.external_series"].add("CPI_EA_SYN", "Euro-area consumer price index, 2025-01 = 100 (SYNTHETIC)", "index",
                                        p, dec(round(cpi, 2)), pub, "SYNTHETIC - not Eurostat data")
        t["market.external_series"].add("EURIBOR3M_SYN", "3-month euro interbank rate, monthly average (SYNTHETIC)", "%", p,
                                        dec(euribor[i]), p_end(p), "SYNTHETIC - seed rate_vintage 3.2% at 30 Sep 2026")
        t["market.external_series"].add("DIESEL_SYN", "Diesel price, monthly average (SYNTHETIC)", "EUR/litre", p,
                                        dec(diesel[p]), p_end(p), "SYNTHETIC - seed driver dr-fuel")

    # ---- positions (HR restricted) ---------------------------------------------------------------------------------
    cdl_positions(t, fte, rng(tenant, "positions"))

    # ---- commitments ------------------------------------------------------------------------------------------------
    plan_lines = cdl_budget_lines(lines, fte, led, ent_code)
    proc = cdl_commitments(t, led, plan_lines, owner, rng(tenant, "commitments"))

    plan, opening = cdl_plan(lines, fte, rf, led, vol_act, price_act, wc, plan_lines, proc, cost)
    facts = {"ledger": led, "rf": rf, "proc": proc, "entities": cfg["entities"], "parent": "cdl-hq", "lines": lines}
    return Company(tenant, t, plan, opening, facts)


def cdl_positions(t: dict[str, Table], fte: dict, r: random.Random) -> None:
    titles = {"Production": [("Line operator", "B", 0.92, 0.8), ("Shift lead", "C", 1.25, 0.2)],
              "Transport": [("Driver", "C", 1.0, 1.0)],
              "Warehouse": [("Warehouse operative", "B", 0.95, 0.85), ("Warehouse lead", "C", 1.3, 0.15)],
              "Stores": [("Store staff", "B", 0.93, 0.9), ("Store manager", "D", 1.6, 0.1)],
              "Field service": [("Field technician", "C", 0.97, 0.85), ("Service planner", "C", 1.15, 0.15)],
              "Finance & HR": [("Finance specialist", "C", 0.95, 0.6), ("HR advisor", "C", 0.9, 0.25), ("Controller", "D", 1.4, 0.15)]}
    rows = t["hr_core.headcount_monthly"].dicts()
    n = 0
    for bu, dept, _cc, ent, *_x in CDL_DEPTS:
        oct_ = next(x for x in rows if x["period_key"] == CUTOFF and x["bu_id"] == bu and x["department"] == dept)
        filled = int(oct_["fte_closing"])
        annual = (oct_["payroll_cost"] + oct_["benefits_cost"]) * 12
        mix = titles[dept]
        counts = split_int(filled, [m[3] for m in mix])
        specs = [(m[0], m[1], m[2]) for m, c in zip(mix, counts) for _ in range(c)]
        parts = split(annual, [s[2] * (1 + r.uniform(-0.05, 0.05)) for s in specs])
        for (title, grade, _f), cost in zip(specs, parts):
            n += 1
            start = date(2008 + r.randrange(18), 1 + r.randrange(12), 1)
            t["hr_core.position"].add(f"POS-CDL-{n:04d}", ent, bu, dept, title, grade, Decimal("1.00"), "FILLED", cost,
                                      start, None)
        avg = annual / filled
        if dept == "Stores":  # deliberate M6 case: a leaver's position still marked filled
            n += 1
            t["hr_core.position"].add(f"POS-CDL-{n:04d}", ent, bu, dept, "Store staff", "B", Decimal("1.00"), "FILLED",
                                      q(avg * Decimal("0.93")), date(2019, 4, 1),
                                      "INCONSISTENT (deliberate demo case): holder left in September 2026, position not closed; "
                                      "filled positions exceed headcount by 1 FTE")
    vac = [  # seed position / wf_requisition vacancies; frozen positions synthetic
        ("cdl-hq", "u-mfg", "Maintenance", "Maintenance engineer", "D", 2, "OPEN", date(2027, 1, 1), 6100 * 12, "seed pos-2 / rq-2 sourcing"),
        ("cdl-hq", "u-mfg", "Maintenance", "Maintenance engineer", "D", 2, "APPROVED_VAC", date(2027, 1, 1), 6100 * 12, "seed pos-2 / rq-3 approved"),
        ("cdl-dis", "u-dist", "Transport", "Driver", "C", 3, "OPEN", date(2026, 12, 1), 4200 * 12, "seed pos-4 / rq-1 offer"),
        ("cdl-ret", "u-ret", "Stores", "Store staff, new branch", "B", 14, "APPROVED_VAC", date(2027, 3, 1), 2400 * 12, "seed pos-7 / rq-4"),
        ("cdl-hq", "u-shs", "Finance & HR", "Payroll specialist", "C", 1, "OPEN", date(2026, 11, 1), 6900 * 12, "seed rq-6 accepted"),
        ("cdl-dis", "u-dist", "Warehouse", "Warehouse operative", "B", 2, "FROZEN", date(2026, 7, 1), 2800 * 12, "synthetic"),
        ("cdl-ret", "u-ret", "Stores", "Store staff", "B", 3, "FROZEN", date(2026, 5, 1), 2700 * 12, "synthetic"),
    ]
    for ent, bu, dept, title, grade, cnt, st, start, annual, note in vac:
        for _ in range(cnt):
            n += 1
            t["hr_core.position"].add(f"POS-CDL-{n:04d}", ent, bu, dept, title, grade, Decimal("1.00"), st, q(annual), start, note)


def cdl_budget_lines(lines: dict, fte: dict, led: Ledger, ent_code: dict) -> list[dict[str, Any]]:
    """FY2026 approved budget, monthly by entity / unit / cost centre / account (EUR)."""
    bu_ent = {u[0]: u[1] for u in CDL_UNITS}
    owner = {u[0]: u[4] for u in CDL_UNITS}
    acct_line = {a[0]: a[4] for a in CDL_ACCOUNTS}
    out: list[dict[str, Any]] = []

    def put(e: str, bu: str, cc: str, a: str, p: str, amt: Any, who: str) -> None:
        out.append({"entity_id": e, "bu_id": bu, "cost_center_id": cc, "account_id": a, "line": acct_line[a], "period": p,
                    "amount": money(amt), "owner_email": who})

    for _lid, ln in lines.items():
        bu = ln["bu"]
        for p, v in ln["budget"].items():
            amt = Decimal(v) * 1000
            if ln["cc"]:
                put(bu_ent[bu], bu, ln["cc"], ln["acct"], p, amt, owner[bu])
            else:
                keys = [k for k in fte if k[0] == bu]
                shares = [fte[k]["2026-01"]["opening"] for k in keys]
                ccs = {(d[0], d[1]): d[2] for d in CDL_DEPTS}
                for k, part in zip(keys, split(amt, shares)):
                    put(bu_ent[bu], bu, ccs[k], ln["acct"], p, part, owner[bu])
    # depreciation and interest at their 2026 run-rate, tax at 25% of the budget profit (synthetic)
    ents = [e[0] for e in CDL_ENTITIES]
    dep_cc = {"cdl-hq": ("u-mfg", "cc-mfg-prd"), "cdl-dis": ("u-dist", "cc-dis-whs"), "cdl-ret": ("u-ret", "cc-ret-str"),
              "cdl-svc": ("u-svc", "cc-svc-fld")}
    ctrl = "tom.bakker@cedarline.example"
    for e in ents:
        dep = q(sum((-led.by_line(p, e).get("depreciation", D0) for p in ACTUAL[12:]), D0) / 10 / 1000) * 1000
        intr = q(sum((-led.by_line(p, e).get("interest", D0) for p in ACTUAL[12:15]), D0) / 3 / 1000) * 1000
        for p in P26:
            bu, cc = dep_cc[e]
            put(e, bu, cc, "gl-4900", p, -dep, ctrl)
            if intr:
                put(e, "u-shs", "cc-shs-fin", "gl-9000", p, -intr, ctrl)
            pbt = sum((Decimal(str(x["amount"])) for x in out if x["entity_id"] == e and x["period"] == p), D0)
            if pbt > 0:
                put(e, bu, cc, "gl-9500", p, -q(pbt * Decimal("0.25")), ctrl)
    return out


def cdl_commitments(t: dict[str, Table], led: Ledger, plan_lines: list[dict], owner: dict, r: random.Random) -> Procurement:
    ent_code = {e[0]: e[1] for e in CDL_ENTITIES}
    cc_bu = {c[0]: c[1] for c in CDL_CCS}
    bu_ent = {u[0]: u[1] for u in CDL_UNITS}
    codes = {  # budget code -> (cost centre, account, description)
        "BC-MFG-PRD-7000": ("cc-mfg-prd", "gl-7000", "Production materials"),
        "BC-MFG-MNT-4800": ("cc-mfg-mnt", "gl-4800", "Maintenance contractors and other"),
        "BC-DIS-TRN-7200": ("cc-dis-trn", "gl-7200", "Fuel and freight"),
        "BC-DIS-TRN-7300": ("cc-dis-trn", "gl-7300", "Subcontracted transport"),
        "BC-DIS-WHS-4700": ("cc-dis-whs", "gl-4700", "Warehouse rent and utilities"),
        "BC-RET-STR-7100": ("cc-ret-str", "gl-7100", "Goods for resale"),
        "BC-RET-STR-4700": ("cc-ret-str", "gl-4700", "Store rent and utilities"),
        "BC-RET-MKT-4500": ("cc-ret-mkt", "gl-4500", "Marketing"),
        "BC-SVC-FLD-7400": ("cc-svc-fld", "gl-7400", "Parts and subcontractors"),
        "BC-SVC-FLD-4800": ("cc-svc-fld", "gl-4800", "Other field service costs"),
        "BC-SVC-FLD-4000": ("cc-svc-fld", "gl-4000", "Contractors (booked to personnel)"),
        "BC-SHS-IT-4600": ("cc-shs-it", "gl-4600", "IT and licences"),
    }
    for code, (cc, a, d) in codes.items():
        t["erp_master.budget_code"].add(code, cc, a, d)
    meta = {code: (bu_ent[cc_bu[cc]], cc, a) for code, (cc, a, _d) in codes.items()}
    proc = Procurement(t, "", ent_code, meta)
    req = {cc: owner[cc_bu[cc]] for cc, _b, _c, _n in CDL_CCS}

    def seed_po(po_no: str, code: str, supplier: str, amount: int, created: date, invoices: list[tuple[str, int]]) -> None:
        cc = codes[code][0]
        pr_no = proc.pr(code, amount, created - timedelta(days=5), req[cc], f"{supplier} framework order")
        proc.po(pr_no, supplier, created, f"{supplier} framework order (seed {po_no})", po_no=po_no)
        for p, amt in invoices:
            proc.gr(po_no, amt, on(p, 12))
            proc.invoice(po_no, amt, on(p, 22))

    # seed_budget.commitment (EUR k): committed vs spent
    seed_po("PO-4412", "BC-DIS-TRN-7200", "Fuel card provider", 820_000, date(2026, 5, 4),
            [("2026-06", 122_000), ("2026-07", 122_000), ("2026-08", 122_000), ("2026-09", 122_000), ("2026-10", 122_000)])
    seed_po("PO-4420", "BC-RET-MKT-4500", "Media agency", 400_000, date(2026, 7, 1), [("2026-08", 130_000), ("2026-09", 130_000)])
    seed_po("PO-4378", "BC-SHS-IT-4600", "Planning tool vendor", 650_000, date(2026, 2, 2),
            [("2026-03", 175_000), ("2026-04", 175_000), ("2026-06", 115_000), ("2026-09", 115_000)])
    seed_po("PO-4391", "BC-MFG-PRD-7000", "Steel supplier", 3_100_000, date(2026, 3, 10),
            [(p, 350_000) for p in ("2026-04", "2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10")])
    seed_po("PO-4405", "BC-SVC-FLD-4000", "Contractor pool", 300_000, date(2026, 6, 15), [("2026-08", 70_000), ("2026-10", 70_000)])

    # edge cases the M6 tests need (synthetic)
    pr = proc.pr("BC-RET-STR-4700", 48_000, date(2026, 8, 28), req["cc-ret-str"], "Store deep cleaning, Q3")
    po = proc.po(pr, "Ravelijn Cleaning (fictional)", date(2026, 9, 1), "Store deep cleaning, Q3")
    proc.gr(po, 48_000, date(2026, 9, 12))
    proc.invoice(po, 48_000, date(2026, 9, 20), ref="RC-2026-0917")
    proc.invoice(po, 48_000, date(2026, 9, 27), ref="RC-2026-0917")  # duplicate invoice: same vendor reference, matched twice
    pr = proc.pr("BC-SVC-FLD-7400", 250_000, date(2026, 8, 3), req["cc-svc-fld"], "Spare parts, autumn service campaign")
    po = proc.po(pr, "Oostmark Parts (fictional)", date(2026, 8, 6), "Spare parts, autumn service campaign")
    proc.gr(po, 150_000, date(2026, 8, 20))  # partial receipt
    proc.invoice(po, 150_000, date(2026, 8, 26))
    pr = proc.pr("BC-DIS-WHS-4700", 80_000, date(2026, 6, 1), req["cc-dis-whs"], "Racking repair, aisle 4")
    po = proc.po(pr, "Lindenhof Facility Services (fictional)", date(2026, 6, 3), "Racking repair, aisle 4")
    g1 = proc.gr(po, 80_000, date(2026, 6, 10))
    proc.gr(po, -80_000, date(2026, 6, 12), reversal_of=g1)  # goods receipt reversed (booked on the wrong delivery)
    proc.gr(po, 80_000, date(2026, 6, 18))
    proc.invoice(po, 80_000, date(2026, 6, 25))
    pr = proc.pr("BC-SHS-IT-4600", 45_000, date(2026, 6, 26), req["cc-shs-it"], "Security review licences")
    po = proc.po(pr, "Brightgate Software (fictional)", date(2026, 6, 29), "Security review licences")
    proc.gr(po, 45_000, date(2026, 7, 3))
    proc.invoice(po, 45_000, date(2026, 7, 8), ref="BG-7781", status="REVERSED")  # posted with the wrong VAT, reversed
    proc.invoice(po, 45_000, date(2026, 7, 15), ref="BG-7781-C")
    proc.pr("BC-RET-MKT-4500", 30_000, date(2026, 9, 2), req["cc-ret-mkt"], "Loyalty relaunch flyers", status="CNL")  # cancelled PR
    proc.invoice(None, 12_400, date(2026, 10, 5), vendor="Regional utility company (fictional)", ref="UT-2026-10-118",
                 entity="cdl-dis", cell=("cc-dis-whs", "gl-4700"))  # invoice without a purchase order
    pr = proc.pr("BC-DIS-TRN-7300", 120_000, date(2026, 5, 4), req["cc-dis-trn"], "Peak-season haulage, May")
    po = proc.po(pr, "Delta Haulage Partners (fictional)", date(2026, 5, 6), "Peak-season haulage, May")
    proc.gr(po, 120_000, date(2026, 5, 20))
    proc.invoice(po, 131_500, date(2026, 5, 28))  # over-invoiced: 11,500 above the order (extra trips not ordered)

    targets = ("BC-DIS-TRN-7200", "BC-RET-MKT-4500")
    synth_chains(proc, [c for c in codes if c not in targets and c != "BC-SVC-FLD-4000"], led, r, CDL_SUPPLIERS, req, 500, (4, 8))
    # budget availability: Distribution fuel overspent (-8%), Retail marketing near exhausted (4% left)
    size_to_availability(proc, plan_lines, led, "BC-DIS-TRN-7200", Decimal("-0.08"), "Polderline Fuel Services (fictional)",
                         "Diesel supply November-December 2026", req["cc-dis-trn"], 500)
    size_to_availability(proc, plan_lines, led, "BC-RET-MKT-4500", Decimal("0.04"), "Harbourview Media (fictional)",
                         "Winter campaign media", req["cc-ret-mkt"], 500)
    proc.write()
    return proc


def availability(proc: Procurement, plan_lines: list[dict], led: Ledger, code: str) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    _e, cc, a = proc.code_meta[code]
    fy = -sum((Decimal(str(x["amount"])) for x in plan_lines if x["cost_center_id"] == cc and x["account_id"] == a), D0)
    actual = -sum((v for (p, _e2, _b, c, aa), v in led.pl.items() if p.startswith("2026") and p <= CUTOFF and c == cc and aa == a), D0)
    reserved = sum((pr["amount"] for pr in proc.prs.values() if pr["code"] == code and not pr["po"] and pr["status"] in (None, "APP")), D0)
    open_c = proc.open_commitment(code) + reserved
    return fy, actual, open_c, fy - actual - open_c


def size_to_availability(proc: Procurement, plan_lines: list[dict], led: Ledger, code: str, share: Decimal, supplier: str,
                         text: str, requester: str, unit: int) -> None:
    """Add an open order so the code's availability lands at share x its FY budget (no order when it is already there)."""
    fy, _actual, _open, avail = availability(proc, plan_lines, led, code)
    amount = q(math.floor(float(avail - fy * share) / unit) * unit)
    if amount <= 0:
        return
    pr_no = proc.pr(code, amount, date(2026, 10, 19), requester, text)
    proc.po(pr_no, supplier, date(2026, 10, 21), text)


def cdl_plan(lines: dict, fte: dict, rf: dict, led: Ledger, vol_act: dict, price_act: dict, wc: dict,
             budget_lines: list[dict], proc: Procurement, cost: dict) -> tuple[dict[str, Any], dict[str, Any]]:
    bu_ent = {u[0]: u[1] for u in CDL_UNITS}
    owner = {u[0]: u[4] for u in CDL_UNITS}
    ents = [e[0] for e in CDL_ENTITIES]
    acct_line = {a[0]: a[4] for a in CDL_ACCOUNTS}
    ytd = [p for p in ACTUAL if p.startswith("2026")]

    def ytd_line(e: str, line: str) -> Decimal:
        return -sum((led.by_line(p, e).get(line, D0) for p in ytd), D0)

    rev_ytd = {e: -ytd_line(e, "revenue") for e in ents}
    drivers: list[dict[str, Any]] = []

    def drv(did: str, name: str, section: str, unit: str, e: str | None, role: str, lo: float, hi: float, exposure: str,
            source: str, values: dict[str, float], engine: bool = True) -> None:
        drivers.append({"driver_id": did, "name": name, "section": section, "unit": unit, "entity_id": e, "owner_role": role,
                        "min": lo, "max": hi, "exposure": exposure, "source": source, "engine_input": engine,
                        "values": {p: values[p] for p in FORWARD}})

    # budget prices / volumes FY2026 (synthetic budget prices; seed prior 0.502 for the Distribution rate)
    budget_drivers = []
    for e, (bu, unit, _p25, pb, _p26, *_x) in CDL_REV.items():
        for p in P26:
            rev_b = Decimal(lines[REV_LINE[bu]]["budget"][p]) * 1000
            budget_drivers.append({"entity_id": e, "driver_id": "volume", "period": p, "value": round(float(rev_b) / pb, 6)})
            budget_drivers.append({"entity_id": e, "driver_id": "price", "period": p, "value": pb})
    # forward drivers
    draft3 = {"u-mfg": (50100, -34800), "u-dist": (21000, -12900), "u-ret": (29700, -16200), "u-svc": (11500, -4100), "u-shs": (0, -2500)}
    for e, (bu, unit, _p25, pb, p26, v27, pr27, vb, pbnd) in CDL_REV.items():
        vols, prices = {}, {}
        act_v = sum((vol_act[(p, e)] for p in ytd), D0)
        bud_v = sum((Decimal(str(x["value"])) for x in budget_drivers if x["entity_id"] == e and x["driver_id"] == "volume"
                     and x["period"] <= CUTOFF), D0)
        ratio = float(act_v / bud_v)
        mean_price = float(rev_ytd[e] / act_v)
        for p in FORWARD:
            if p < "2027":
                bv = next(x["value"] for x in budget_drivers if x["entity_id"] == e and x["driver_id"] == "volume" and x["period"] == p)
                vols[p], prices[p] = round(bv * ratio), round(mean_price, 2)
            else:
                vols[p], prices[p] = round(v27 * 1000 * W12[mnum(p) - 1]), pr27
        seasonal_lo = round(vb[0] * 1000 * min(W12)), round(vb[1] * 1000 * max(W12))
        drv("volume", f"{unit.capitalize()} sold", "revenue", f"{unit}/month", e, "budget_owner", seasonal_lo[0], seasonal_lo[1],
            "revenue", "Nov-Dec 2026: FY2026 budget volume x YTD actual/budget ratio; 2027: seed FY2027 draft 3 unit_driver "
            f"({v27} k {unit}/yr) x seed monthly weights", vols)
        drv("price", f"Average price per {unit.rstrip('s')}", "revenue", f"EUR/{unit.rstrip('s')}", e, "budget_owner", pbnd[0],
            pbnd[1], "revenue", f"Nov-Dec 2026: YTD actual average; 2027: seed FY2027 draft 3 price {pr27}", prices)
    shares_2026 = {}
    for e in ents:
        cogs, oth = ytd_line(e, "cogs"), ytd_line(e, "other_opex")
        shares_2026[e] = (cogs, oth)
    for e in ents:
        bus = [u for u in draft3 if bu_ent[u] == e]
        rev27 = sum((Decimal(draft3[u][0]) for u in bus), D0)
        opcost = -sum((Decimal(draft3[u][1]) for u in bus), D0)
        cogs26, oth26 = shares_2026[e]
        # the Shared services operating cost (IT) is other opex; the rest splits by the 2026 cogs / other mix
        shs = Decimal(2500) if "u-shs" in bus else D0
        rest = opcost - shs
        mix = cogs26 / (cogs26 + oth26 - (Decimal(2240_000) if "u-shs" in bus else D0))
        cogs27 = rest * mix
        oth27 = (rest - cogs27 + shs) * 1000 / 12
        cpct26 = float(cogs26 / rev_ytd[e] * 100)
        cpct27 = float(cogs27 / rev27 * 100)
        cvals = {p: round(cpct26 if p < "2027" else cpct27, 2) for p in FORWARD}
        ovals = {p: money(oth26 / 10 if p < "2027" else oth27) for p in FORWARD}
        drv("cogs_pct", "Cost of sales, share of revenue", "cost_inflation", "%", e, "budget_owner", round(min(cvals.values()) - 5, 1),
            round(max(cvals.values()) + 5, 1), "cogs", "Nov-Dec 2026: YTD actual; 2027: seed FY2027 draft 3 operating cost split "
            "by the 2026 cost-of-sales mix", cvals)
        drv("other_opex", "Other operating cost per month", "cost_inflation", "EUR/month", e, "budget_owner",
            round(min(ovals.values()) * 0.8, -3), round(max(ovals.values()) * 1.2, -3), "other_opex",
            "Nov-Dec 2026: YTD actual run-rate; 2027: seed FY2027 draft 3 (nominal)", ovals)
        drv("inflation_pct", "Cost inflation on other opex (annual)", "cost_inflation", "%", e, "fpa_analyst", 0.0, 6.0,
            "other_opex", "Held at 0: the other-opex values are nominal plan values (draft 3 includes price rises); "
            "a scenario raises it", {p: 0.0 for p in FORWARD})
        last3 = ACTUAL[-3:]
        for i, (code, name) in enumerate((("dso_days", "Days sales outstanding"), ("dio_days", "Days inventory outstanding"),
                                          ("dpo_days", "Days payables outstanding"))):
            v = round(sum(wc[(p, e)][i] for p in last3) / 3, 1)
            drv(code, name, "working_capital", "days", e, "treasury", max(0.0, round(v - 15)), round(v + 20),
                "cash", "Average of Aug-Oct 2026 actuals (driver_actual)", {p: v for p in FORWARD})
        rep = 133333.33 if e == "cdl-hq" else 0.0
        drv("scheduled_repayment", "Scheduled term-loan repayment", "capital_financing", "EUR/month", e, "treasury", 0.0,
            rep * 2, "cash", "Term loan TL-CDL-2023 amortisation (treasury.debt_facility)" if rep else "No term debt in this entity",
            {p: rep for p in FORWARD})
    # information drivers (not engine inputs): seed drivers the Drivers tab shows
    drv("diesel_price", "Diesel price", "operations", "EUR/litre", "cdl-dis", "budget_owner", 1.40, 1.80, "cogs",
        "seed driver dr-fuel 1.62 (market curve, sample)", {p: 1.62 for p in FORWARD}, engine=False)
    drv("pay_increase_pct", "Pay increase from April 2027", "workforce", "%", None, "hr_partner", 2.5, 4.5, "personnel",
        "seed driver dr-pay 3.5 (collective agreement draft)", {p: (3.5 if p >= "2027-04" else 0.0) for p in FORWARD}, engine=False)

    # ---- workforce plan ---------------------------------------------------------------------------------------------
    r = rng("cedarline_group", "workforce_plan")
    planned = {("u-dist", "Transport", "2026-12"): 3, ("u-mfg", "Maintenance", "2027-02"): 2, ("u-mfg", "Maintenance", "2027-03"): 2,
               ("u-ret", "Stores", "2027-03"): 14, ("u-svc", "Field service", "2027-02"): 2, ("u-shs", "Finance & HR", "2026-11"): 1}
    attrition = {"Production": 0.6, "Transport": 0.9, "Warehouse": 0.4, "Stores": 0.8, "Field service": 0.3, "Finance & HR": 0.1,
                 "Maintenance": 0.0}
    wf_rows = []
    hr_oct = {(x["bu_id"], x["department"]): x for x in rf_hr_rows(cost, fte)}
    depts = [(d[0], d[1], d[3]) for d in CDL_DEPTS] + [("u-mfg", "Maintenance", "cdl-hq")]
    for bu, dept, e in depts:
        if (bu, dept) in hr_oct:
            x = hr_oct[(bu, dept)]
            salary = float(x["payroll"]) / float(x["avg"])
        else:
            salary = 6100 / (1 + CDL_BENEFITS_PCT / 100 + CDL_BONUS_PCT / 100)  # seed wf_rate grade D 6.1 k/month
        for p in FORWARD:
            ex = 1 if r.random() < attrition[dept] else 0
            hires = ex + planned.get((bu, dept, p), 0)
            wf_rows.append({"entity_id": e, "bu_id": bu, "department": dept, "period": p, "hires": hires, "exits": ex,
                            "transfers_in": 0, "transfers_out": 0,
                            "cost_per_fte_month": round(salary * (1.035 if p >= "2027-04" else 1.0), 2),
                            "benefits_pct": CDL_BENEFITS_PCT, "bonus_pct": CDL_BONUS_PCT})

    # ---- capex plan (seed cx_quarter forecasts, base = approved and committed spend) ------------------------------
    capex_plan = []
    proj = [("cdl-hq", "Line 4 retrofit", "approved", {"2027-01": 220_000, "2027-02": 220_000, "2027-03": 220_000}),
            ("cdl-ret", "New retail branch", "approved", {"2027-01": 360_000, "2027-02": 360_000, "2027-03": 360_000,
                                                          "2027-04": 120_000, "2027-05": 120_000, "2027-06": 120_000}),
            ("cdl-hq", "Planning tool upgrade", "approved", {"2027-01": 110_000}),
            ("cdl-dis", "Distribution centre automation - committed orders", "committed",
             {"2027-01": 400_000, "2027-02": 400_000, "2027-03": 400_000})]
    sustaining = {"cdl-hq": 95_000, "cdl-dis": 40_000, "cdl-ret": 30_000, "cdl-svc": 15_000}
    for e, name, st, vals in proj:
        for p, v in vals.items():
            capex_plan.append({"entity_id": e, "period": p, "amount": float(v), "project": name, "status": st})
    for e, v in sustaining.items():
        for p in FORWARD:
            capex_plan.append({"entity_id": e, "period": p, "amount": float(v), "project": "Sustaining capex", "status": "approved"})
    # seed cx_quarter phasing of cx-dc (Q1-Q4 2027: 25/30/20/10 of plan) applied to the uncommitted rest 6,450 - 1,200 k
    dc_q = split(Decimal(5_250_000), [0.25, 0.30, 0.20, 0.10])
    dc_phase2 = {f"2027-{qi * 3 + m + 1:02d}": v for qi, qa in enumerate(dc_q) for m, v in enumerate(split(qa, [1.0, 1.0, 1.0]))}

    # ---- budgets -----------------------------------------------------------------------------------------------------
    targets = {"u-mfg": 51000, "u-dist": 22000, "u-ret": 29500, "u-svc": 11800}  # seed bv-target, EUR k revenue
    subs = [("u-mfg", "submitted", 49200, "2026-10-30"), ("u-dist", "in_progress", None, None), ("u-ret", "submitted", 29900, "2026-10-31"),
            ("u-svc", "submitted", 11300, "2026-10-30"), ("u-shs", "not_started", None, None)]  # seed submission / bv-sub2
    draft_lines = []
    personnel27 = {"u-mfg": -6500, "u-ret": -6900, "u-svc": -4200}  # seed bv-draft3 Personnel
    main = {"u-mfg": ("cc-mfg-prd", "gl-7000", "cc-mfg-mnt", "gl-4800"), "u-ret": ("cc-ret-str", "gl-7100", "cc-ret-str", "gl-4700"),
            "u-svc": ("cc-svc-fld", "gl-7400", "cc-svc-fld", "gl-4800")}
    for bu, st, sub_rev, _on in subs:
        if st != "submitted":
            continue
        e = bu_ent[bu]
        cc_rev, a_cogs, cc_oth, a_oth = main[bu]
        cogs_pct = next(d for d in drivers if d["driver_id"] == "cogs_pct" and d["entity_id"] == e)["values"]["2027-01"]
        rev = Decimal(sub_rev) * 1000
        opcost = Decimal(-draft3[bu][1]) * 1000
        cogs = q(rev * dec(cogs_pct) / 100)
        for line_acct, cc, total in (("gl-8000", cc_rev, rev), (a_cogs, cc_rev, -cogs), (a_oth, cc_oth, -(opcost - cogs)),
                                     ("gl-4000", cc_rev, Decimal(personnel27[bu]) * 1000)):
            for p, part in zip([f"2027-{m:02d}" for m in range(1, 13)], split(total, W12)):
                draft_lines.append({"entity_id": e, "bu_id": bu, "cost_center_id": cc, "account_id": line_acct,
                                    "line": acct_line[line_acct], "period": p, "amount": money(part), "owner_email": owner[bu]})
    budgets = [
        {"plan_id": "FY2026-approved", "fiscal_year": 2026, "status": "approved", "approved_by": "iris.vermeulen@cedarline.example",
         "approved_on": "2025-12-12", "source": "seed budget_version bv-fy26 (budget YTD Oct 2026 = seed budget_line.budget; "
         "monthly spread = seed budget_month)", "lines": budget_lines, "budget_drivers": budget_drivers},
        {"plan_id": "FY2027-draft", "fiscal_year": 2027, "status": "draft",
         "source": "seed bv-target (targets), seed submission and bv-sub2 (submissions), seed bv-draft3 (costs)",
         "targets": [{"bu_id": bu, "line": "revenue", "amount": float(v * 1000), "owner_email": "iris.vermeulen@cedarline.example"}
                     for bu, v in targets.items()],
         "submissions": [{"bu_id": bu, "owner_email": owner[bu], "state": st, "due": "2026-11-08",
                          "submitted_on": so, "submitted_amount": float(v * 1000) if v else None, "line": "revenue"}
                         for bu, st, v, so in subs],
         "lines": draft_lines},
    ]

    # ---- policies, presets, people, projects ------------------------------------------------------------------------------
    policies = {
        "cash_floor": 18_000_000.0, "cash_floor_scope": "group", "treasury_entity_id": "cdl-hq",
        "tax_rate": 0.25, "depreciation_rate_annual": 0.08, "facility_limit": 2_500_000.0, "facility_rate_pct": 4.7,
        "debt_rate_pct": 4.2, "materiality_pct": 5.0, "materiality_abs": 50_000.0, "pr_reserves_budget": True,
        "dividend_schedule": {"2027-05": 1_000_000.0}, "dividend_entity_id": "cdl-hq", "auto_repay_facility": True,
        "bonus_payment_month": 3, "net_debt_to_ebitda_max": 3.5, "headcount_cap_fte": 620, "capex_envelope": 9_000_000.0,
        "units": {"tax_rate": "fraction", "depreciation_rate_annual": "fraction", "facility_rate_pct": "percent",
                  "debt_rate_pct": "percent", "materiality_pct": "percent", "amounts": "EUR"},
        "sources": {"cash_floor": "seed policy pol-min-cash 18,000 EUR k (sample policy)",
                    "materiality": "seed policies pol-mat-pct 5% and pol-mat-abs 50 EUR k",
                    "tax_rate": "SAMPLE ASSUMPTION (25%), not tax advice", "depreciation_rate_annual": "SAMPLE ASSUMPTION",
                    "facility": "synthetic revolver RCF-CDL-2024", "debt_rate_pct": "synthetic: seed 3-month rate 3.2% + 1.0% margin",
                    "headcount_cap_fte": "seed policy_bound pb-hc", "capex_envelope": "seed policy_bound pb-capex",
                    "dividend_schedule": "synthetic"},
    }
    presets = [
        {"name": "Base", "description": "The plan as the drivers stand (seed scenario sc-base)", "deltas": []},
        {"name": "Upside", "description": "Renewals hold a 3% price rise from January 2027 (seed scenario sc-up 'Price up 3%')",
         "deltas": [{"driver_id": "price", "entity_id": None, "period_from": "2027-01", "pct_change": 3.0,
                     "reason": "Renewal price programme holds"}]},
        {"name": "Downside", "description": "Volume down 8% (seed scenario sc-down), renewals 2% cheaper and customers pay "
         "15 days later; breaches the minimum cash of 18,000 k", "deltas": [
            {"driver_id": "volume", "entity_id": None, "period_from": "2026-11", "pct_change": -8.0, "reason": "Export and contract volume falls 8%"},
            {"driver_id": "price", "entity_id": None, "period_from": "2027-01", "pct_change": -2.0,
             "reason": "Renewals priced below the plan rate (seed evidence ev-3: 2.8% below the budget rate)"},
            {"driver_id": "dso_days", "entity_id": None, "period_from": "2026-11", "abs_change": 15.0,
             "reason": "Customers stretch payment terms by 15 days"}]},
    ]
    people = [{"email": em, "name": nm, "title": ti, "roles": ro, "scope": sc, "source": so} for em, nm, ti, ro, sc, so in CDL_PEOPLE]
    projects = [
        {"template": "W05", "title": "Distribution centre automation", "status": "blocked", "owner_email": "ruben.dewit@cedarline.example",
         "entity_id": "cdl-dis", "bu_id": "u-dist", "fiscal_year": 2027, "current_step": "Review risk & change",
         "blocked_reason": "Benefit evidence for labour savings is missing: the business case (v3) claims 'Labour savings, picking' "
         "and 'Error-rate reduction' without evidence", "source": "seed project pr-dc, capex cx-dc, run-dc",
         "capex_request": {"description": "Phase 2: the uncommitted rest of the project (seed EAC 7,350 k less actual 900 k "
                           "and committed orders 1,200 k), not in the base capex plan until gate 2 passes",
                           "entity_id": "cdl-dis", "phasing": {p: float(v) for p, v in dc_phase2.items()},
                           "benefits": "seed cx_benefit: labour savings 1,150 k and error-rate reduction 300 k a year from 2028, unverified"}},
        {"template": "W01", "title": "FY2027 budget", "status": "active", "owner_email": "daan.kuipers@cedarline.example",
         "entity_id": None, "bu_id": None, "fiscal_year": 2027, "current_step": "Challenge variances", "blocked_reason": None,
         "source": "seed project pr-fy27"},
        {"template": "W02", "title": "Q4 rolling forecast", "status": "active", "owner_email": "mei.tan@cedarline.example",
         "entity_id": None, "bu_id": None, "fiscal_year": 2026, "current_step": "Compare baselines & models", "blocked_reason": None,
         "source": "seed project pr-q4fc"},
        {"template": "W06", "title": "Distribution driver staffing", "status": "active", "owner_email": "sara.elidrissi@cedarline.example",
         "entity_id": "cdl-dis", "bu_id": "u-dist", "fiscal_year": 2027, "current_step": "Plan cost & capacity", "blocked_reason": None,
         "source": "seed project pr-hire"},
    ]
    plan = plan_envelope("cedarline_group", "Cedarline Group", "EUR", "thousands", policies, drivers, wf_rows, budgets,
                         capex_plan, presets, people, projects,
                         eliminations=[{"rule_id": "ic-cash-pool", "kind": "intercompany_balance", "asset_account_id": "gl-1450",
                                        "liability_account_id": "gl-1850", "lines": ["other_assets", "other_liabilities"],
                                        "description": "Cash-pool balances between Cedarline Group B.V. and its subsidiaries "
                                        "net to zero for the group"}])
    return plan, opening_for(rf, ents, "cdl-hq", hr_oct, fte)


def rf_hr_rows(cost: dict, fte: dict) -> list[dict[str, Any]]:
    """October 2026 payroll and average FTE per department (for the plan's cost per FTE)."""
    out = []
    for key, path in fte.items():
        r = path[CUTOFF]
        payroll, _b, _k = hr_cost_split(cost[(CUTOFF, *key)], CDL_BENEFITS_PCT, CDL_BONUS_PCT)
        out.append({"bu_id": key[0], "department": key[1], "payroll": payroll, "avg": (r["opening"] + r["closing"]) / 2})
    return out


def opening_for(rf: dict, ents: list[str], parent: str, _hr: Any, fte: dict) -> dict[str, Any]:
    lines = {}
    for e in ents:
        s = rf["bs"][(CUTOFF, e)]
        agg: dict[str, float] = {}
        for slot, line in BS_SLOTS:
            agg[line] = agg.get(line, 0.0) + float(s[slot])
        lines[e] = agg
    return {"bs": lines, "parent": parent, "fte": {k: path[CUTOFF]["closing"] for k, path in fte.items()}}


def plan_envelope(tenant: str, name: str, ccy: str, scale: str, policies: dict, drivers: list, wf: list, budgets: list,
                  capex: list, presets: list, people: list, projects: list, eliminations: list) -> dict[str, Any]:
    return {"synthetic": True, "label": LABEL, "tenant_id": tenant, "company_name": name, "fixture_version": FIXTURE_VERSION,
            "seed": SEED, "cutoff": CUTOFF, "currency": ccy, "amount_scale": scale, "forward_periods": FORWARD,
            "policies": policies, "eliminations": eliminations, "drivers": drivers, "workforce_plan": wf, "budgets": budgets,
            "capex_plan": capex, "scenario_presets": presets, "people": people, "projects": projects}


# ======================================================================================================== QARNET
FX = Decimal("3.6725")  # og_data.FX: AED per USD (peg)
QEG_ENTITIES = [  # og_data.ENTITIES (ids, codes, names, segments); parent: the corporate entity (seed 'oe-grp' node)
    ("oe-cor", "COR", "Qarnet Corporate", None, "Corporate", "AE"),
    ("oe-ups", "UPS", "Qarnet Upstream", "oe-cor", "Upstream", "AE"),
    ("oe-mid", "MID", "Qarnet Midstream & Gas", "oe-cor", "Midstream", "AE"),
    ("oe-dwn", "DWN", "Qarnet Refining", "oe-cor", "Downstream", "AE"),
    ("oe-mkt", "MKT", "Qarnet Marketing & Trading", "oe-cor", "Downstream", "AE"),
]
QEG_PEOPLE = [  # Qarnet's own people (synthetic; the mock-up borrowed Cedarline's ids): seed seat -> new person
    ("hessa.almansoori@qarnet.example", "Hessa Al Mansoori", "Head of FP&A", ["head_fpa", "fpa_publisher"], [{"kind": "all"}], "seat of seed p-daan"),
    ("khalid.alsuwaidi@qarnet.example", "Khalid Al Suwaidi", "Group CFO", ["cfo"], [{"kind": "all"}], "seat of seed p-iris"),
    ("priya.raman@qarnet.example", "Priya Raman", "FP&A analyst", ["fpa_analyst"], [{"kind": "all"}], "synthetic"),
    ("omar.farouk@qarnet.example", "Omar Farouk", "Group financial controller", ["financial_controller", "budget_owner"],
     [{"kind": "all"}], "seat of seed p-tom (Corporate owner)"),
    ("saeed.alketbi@qarnet.example", "Saeed Al Ketbi", "Budget owner, Upstream", ["budget_owner", "project_owner"],
     [{"kind": "bu", "id": "ob-ups"}], "seat of seed p-ruben (Upstream owner)"),
    ("mariam.alhashemi@qarnet.example", "Mariam Al Hashemi", "Budget owner, Midstream & Gas", ["budget_owner"],
     [{"kind": "bu", "id": "ob-mid"}], "seat of seed p-sara (Midstream owner)"),
    ("rashid.alnuaimi@qarnet.example", "Rashid Al Nuaimi", "Budget owner, Refining", ["budget_owner", "project_owner"],
     [{"kind": "bu", "id": "ob-dwn"}], "seat of seed p-jonas (Refining owner)"),
    ("layla.mahmoud@qarnet.example", "Layla Mahmoud", "Budget owner, Marketing & Trading", ["budget_owner"],
     [{"kind": "bu", "id": "ob-mkt"}], "seat of seed p-mei (Marketing & Trading owner)"),
    ("aisha.alzaabi@qarnet.example", "Aisha Al Zaabi", "HR business partner", ["hr_partner"], [{"kind": "all"}], "synthetic"),
    ("faisal.almarri@qarnet.example", "Faisal Al Marri", "Group treasurer", ["treasury"], [{"kind": "all"}], "synthetic"),
    ("arjun.menon@qarnet.example", "Arjun Menon", "Finance data steward", ["data_steward"], [{"kind": "all"}], "synthetic"),
    ("noura.aldhaheri@qarnet.example", "Noura Al Dhaheri", "Strategy analyst", ["strategy_analyst"], [{"kind": "all"}], "synthetic"),
    ("yousef.alhammadi@qarnet.example", "Yousef Al Hammadi", "Investment committee member", ["investment_committee"],
     [{"kind": "all"}], "synthetic"),
    ("samira.qureshi@qarnet.example", "Samira Qureshi", "Internal auditor (read only)", ["auditor"], [{"kind": "all"}], "synthetic"),
]
QEG_OWNER = {"oe-ups": "saeed.alketbi@qarnet.example", "oe-mid": "mariam.alhashemi@qarnet.example",
             "oe-dwn": "rashid.alnuaimi@qarnet.example", "oe-mkt": "layla.mahmoud@qarnet.example", "oe-cor": "omar.farouk@qarnet.example"}
CC = {  # og_data.CC: entity -> cost centre -> monthly opex budget, AED m
    "oe-ups": {"OPS": 120, "MNT": 60, "HSE": 15, "GNA": 20, "IT": 8},
    "oe-mid": {"OPS": 40, "MNT": 20, "HSE": 6, "GNA": 8, "IT": 3},
    "oe-dwn": {"OPS": 70, "MNT": 45, "HSE": 10, "GNA": 12, "IT": 5},
    "oe-mkt": {"OPS": 15, "GNA": 10, "IT": 4},
    "oe-cor": {"GNA": 45, "IT": 25, "HSE": 5},
}
CC_NAME = {"OPS": "Operations", "MNT": "Maintenance", "HSE": "Health, safety & environment", "GNA": "General & admin", "IT": "IT & digital"}
DA = {"oe-ups": 420, "oe-mid": 90, "oe-dwn": 150, "oe-mkt": 10, "oe-cor": 15}  # og_data.DA, AED m per month
CAPEX_B = {"oe-ups": 300, "oe-mid": 60, "oe-dwn": 80, "oe-mkt": 5, "oe-cor": 10}  # og_data.CAPEX_B
FTE_B = {"oe-ups": 1480, "oe-mid": 420, "oe-dwn": 960, "oe-mkt": 210, "oe-cor": 380}  # og_data og_fte budget FTE
COST_FTE = {"oe-ups": 0.042, "oe-mid": 0.038, "oe-dwn": 0.040, "oe-mkt": 0.036, "oe-cor": 0.045}  # AED m per FTE-month
DEPT_SHARE = {  # synthetic department mix
    "oe-ups": {"OPS": 0.55, "MNT": 0.25, "HSE": 0.08, "GNA": 0.08, "IT": 0.04},
    "oe-mid": {"OPS": 0.55, "MNT": 0.25, "HSE": 0.08, "GNA": 0.08, "IT": 0.04},
    "oe-dwn": {"OPS": 0.50, "MNT": 0.30, "HSE": 0.08, "GNA": 0.08, "IT": 0.04},
    "oe-mkt": {"OPS": 0.60, "GNA": 0.30, "IT": 0.10},
    "oe-cor": {"GNA": 0.70, "IT": 0.20, "HSE": 0.10},
}
QEG_BENEFITS_PCT, QEG_BONUS_PCT = 22.0, 6.0
QEG_WC = {"oe-ups": (30.0, 12.0, 40.0), "oe-mid": (45.0, 6.0, 40.0), "oe-dwn": (25.0, 22.0, 30.0), "oe-mkt": (20.0, 12.0, 28.0),
          "oe-cor": (0.0, 0.0, 30.0)}
QEG_OPEN = {  # Dec 2024, AED (synthetic); the corporate entity's cash is calibrated to the seed's 9,500 m at Dec 2025
    "oe-cor": {"oth_a": 600e6, "oth_l": 900e6, "cap": 8_000e6, "cash": 0},
    "oe-ups": {"oth_a": 1_500e6, "oth_l": 6_000e6, "cap": 15_000e6, "cash": 800e6, "ic": -9_000e6},
    "oe-mid": {"oth_a": 400e6, "oth_l": 800e6, "cap": 3_000e6, "cash": 300e6, "ic": -2_000e6},
    "oe-dwn": {"oth_a": 900e6, "oth_l": 1_500e6, "cap": 5_000e6, "cash": 500e6, "ic": -3_500e6},
    "oe-mkt": {"oth_a": 300e6, "oth_l": 250e6, "cap": 1_000e6, "cash": 300e6, "ic": -500e6},
}
QEG_SUPPLIERS = ["Sandline Rotating Equipment (fictional)", "Dune Valve & Spares (fictional)", "Falcon Bay Chemicals (fictional)",
                 "Crescent Catalyst Services (fictional)", "Pearl Coast Engineering (fictional)", "Oasis Well Services (fictional)",
                 "Mirage Data Systems (fictional)", "Harbourgate Terminals (fictional)", "Saltmarsh Logistics (fictional)"]


def wig(i: int, a: float, k: int = 1) -> float:  # og_data.wig
    return math.sin(i * 1.7 + k) * a


def qeg_driver_paths() -> dict[str, dict[str, dict[str, float]]]:
    """og_data.driver_paths(), verbatim values (actual Jan 2025 - Oct 2026, budget 2026, forecast round 4)."""
    d: dict[str, dict[str, dict[str, float]]] = {}
    p25 = [f"2025-{m:02d}" for m in range(1, 13)]
    p26 = [f"2026-{m:02d}" for m in range(1, 13)]
    p27 = [f"2027-{m:02d}" for m in range(1, 10)]

    def put(code: str, kind: str, periods: list[str], values: list[float]) -> None:
        d.setdefault(code, {}).setdefault(kind, {}).update(dict(zip(periods, values)))

    a26 = p26[:10]
    put("brent", "actual", p25, [82, 83, 80, 79, 78, 77, 76, 77, 78, 76, 75, 76])
    put("brent", "actual", a26, [78, 80, 76, 74, 72, 70, 69, 68, 71, 73])
    put("brent", "budget", p26, [75] * 12)
    put("brent", "fc_r4", p26[9:], [72, 73, 74])
    put("brent", "fc_r4", p27, [74, 74, 75, 75, 75, 76, 76, 76, 76])
    put("ups_prod", "actual", p25, [round(410 + wig(i, 6), 1) for i in range(12)])
    put("ups_prod", "actual", a26, [421, 423, 419, 405, 398, 418, 390, 417, 422, 424])
    put("ups_prod", "budget", p26, [420] * 12)
    put("ups_prod", "fc_r4", p26[9:], [422] * 3)
    put("ups_prod", "fc_r4", p27, [424, 424, 424, 426, 426, 426, 428, 428, 428])
    put("ups_disc", "actual", p25, [-1.8] * 12)
    put("ups_disc", "actual", a26, [-2.0] * 10)
    put("ups_disc", "budget", p26, [-1.5] * 12)
    put("ups_disc", "fc_r4", p26[9:], [-2.0] * 3)
    put("ups_disc", "fc_r4", p27, [-2.0] * 9)
    put("ups_lift", "actual", p25, [9.1] * 12)
    put("ups_lift", "actual", a26, [9.3, 9.3, 9.3, 10.1, 10.1, 9.3, 9.8, 9.3, 9.3, 9.3])
    put("ups_lift", "budget", p26, [9.0] * 12)
    put("ups_lift", "fc_r4", p26[9:], [9.3] * 3)
    put("ups_lift", "fc_r4", p27, [9.3] * 9)
    put("gas_vol", "actual", p25, [round(1185 + wig(i, 15, 2)) for i in range(12)])
    put("gas_vol", "actual", a26, [1210, 1195, 1205, 1150, 1140, 1190, 1185, 1200, 1210, 1205])
    put("gas_vol", "budget", p26, [1200] * 12)
    put("gas_vol", "fc_r4", p26[9:], [1205] * 3)
    put("gas_vol", "fc_r4", p27, [1210] * 9)
    put("gas_tariff", "actual", p25 + a26, [9.5] * 22)
    put("gas_tariff", "budget", p26, [9.5] * 12)
    put("gas_tariff", "fc_r4", p26[9:], [9.5] * 3)
    put("gas_tariff", "fc_r4", p27, [9.5] * 9)
    put("gas_proc", "actual", p25, [3.1] * 12)
    put("gas_proc", "actual", a26, [3.2] * 10)
    put("gas_proc", "budget", p26, [3.1] * 12)
    put("gas_proc", "fc_r4", p26[9:], [3.2] * 3)
    put("gas_proc", "fc_r4", p27, [3.2] * 9)
    put("ref_thr", "actual", p25, [round(256 + wig(i, 4, 3)) for i in range(12)])
    put("ref_thr", "actual", a26, [258, 262, 255, 240, 235, 259, 261, 263, 262, 264])
    put("ref_thr", "budget", p26, [260, 260, 260, 260, 240, 260, 260, 260, 260, 260, 260, 260])
    put("ref_thr", "fc_r4", p26[9:], [262] * 3)
    put("ref_thr", "fc_r4", p27, [262] * 9)
    put("ref_crack", "actual", p25, [round(7.6 + wig(i, 0.6, 4), 1) for i in range(12)])
    put("ref_crack", "actual", a26, [8.1, 7.9, 7.2, 6.5, 6.0, 6.2, 6.8, 7.4, 7.8, 7.6])
    put("ref_crack", "budget", p26, [7.5] * 12)
    put("ref_crack", "fc_r4", p26[9:], [7.5] * 3)
    put("ref_crack", "fc_r4", p27, [7.4] * 9)
    put("mkt_vol", "actual", p25, [round(296 + wig(i, 5, 5)) for i in range(12)])
    put("mkt_vol", "actual", a26, [298, 302, 305, 295, 296, 300, 308, 310, 304, 306])
    put("mkt_vol", "budget", p26, [300] * 12)
    put("mkt_vol", "fc_r4", p26[9:], [305] * 3)
    put("mkt_vol", "fc_r4", p27, [306] * 9)
    put("mkt_margin", "actual", p25, [2.0] * 12)
    put("mkt_margin", "actual", a26, [2.1, 2.0, 1.9, 1.8, 1.9, 2.0, 2.2, 2.1, 2.0, 2.1])
    put("mkt_margin", "budget", p26, [2.0] * 12)
    put("mkt_margin", "fc_r4", p26[9:], [2.1] * 3)
    put("mkt_margin", "fc_r4", p27, [2.1] * 9)
    for code in d:  # the seed's round-4 forecast stops at Sep 2027: Oct 2027 repeats September (synthetic extension)
        d[code]["fc_r4"]["2027-10"] = d[code]["fc_r4"]["2027-09"]
    return d


QEG_DRIVERS = [  # og_data.DRIVERS: code, name, unit, entity (brent: every entity whose price uses it)
    ("brent", "Brent crude price (synthetic benchmark)", "USD/bbl", ("oe-ups", "oe-dwn", "oe-mkt")),
    ("ups_prod", "Crude production", "kbbl/d", ("oe-ups",)), ("ups_disc", "Realised discount to Brent", "USD/bbl", ("oe-ups",)),
    ("ups_lift", "Lifting cost", "USD/bbl", ("oe-ups",)), ("gas_vol", "Gas processed", "mmscf/d", ("oe-mid",)),
    ("gas_tariff", "Gas tariff", "AED/mscf", ("oe-mid",)), ("gas_proc", "Gas processing cost", "AED/mscf", ("oe-mid",)),
    ("ref_thr", "Refinery throughput", "kbbl/d", ("oe-dwn",)), ("ref_crack", "Refining margin (crack)", "USD/bbl", ("oe-dwn",)),
    ("mkt_vol", "Products marketed", "kbbl/d", ("oe-mkt",)), ("mkt_margin", "Marketing margin", "USD/bbl", ("oe-mkt",)),
]


def qeg_gross(e: str, v: dict[str, float], p: str) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """og_data.gross() in AED without the seed's rounding: (volume, price, revenue, cost of sales). Revenue = volume x
    price exactly, so bridges close."""
    dd = days(p)
    g = {k: dec(x) for k, x in v.items()}
    if e == "oe-ups":
        vol = g["ups_prod"] * dd * 1000
        price = (g["brent"] + g["ups_disc"]) * FX
        cost = vol * g["ups_lift"] * FX
    elif e == "oe-mid":
        vol = g["gas_vol"] * dd * 1000
        price = g["gas_tariff"]
        cost = vol * g["gas_proc"]
    elif e == "oe-dwn":
        vol = g["ref_thr"] * dd * 1000
        price = (g["brent"] + g["ref_crack"]) * FX
        cost = vol * g["brent"] * FX
    elif e == "oe-mkt":
        vol = g["mkt_vol"] * dd * 1000
        price = (g["brent"] + 3) * FX
        cost = vol * (g["brent"] + 3 - g["mkt_margin"]) * FX
    else:
        return D0, D0, D0, D0
    return vol, price, q(vol * price), q(cost)


def opex_actual(e: str, cc: str, p: str, base: float, i: int) -> float:  # og_data.opex_actual, verbatim
    x = base * (1 + wig(i, 0.03, len(cc)))
    if e == "oe-dwn" and cc == "MNT" and p in ("2026-04", "2026-05"):
        x = {"2026-04": 120, "2026-05": 110}[p]
    if e == "oe-ups" and cc == "MNT" and p == "2026-07":
        x = 95
    if e == "oe-cor" and cc == "IT" and "2026-06" <= p <= CUTOFF:
        x = 31
    if e == "oe-ups" and cc == "OPS" and p.startswith("2026"):
        x = base * 1.04
    return round(x, 1)


def qeg_fte_targets(e: str) -> dict[str, int]:
    fb = FTE_B[e]
    out = {"2024-12": round(fb * 0.949)}
    for i, p in enumerate(ACTUAL[:12]):
        out[p] = round(fb * (0.950 + 0.00125 * i))  # synthetic 2025 path into the seed's January 2026 level
    for i, p in enumerate(ACTUAL[12:]):  # og_data og_fte actual FTE
        out[p] = round(fb * (0.965 + i * 0.003) + (12 if e == "oe-dwn" and p in ("2026-04", "2026-05") else 0))
    return out


def qeg_fte_paths(r: random.Random) -> dict[tuple[str, str], dict[str, dict[str, int]]]:
    paths: dict[tuple[str, str], dict[str, dict[str, int]]] = {}
    for e, shares in DEPT_SHARE.items():
        tgt = qeg_fte_targets(e)
        keys = list(shares)
        temps = {p: (12 if e == "oe-dwn" and p in ("2026-04", "2026-05") else 0) for p in ["2024-12"] + ACTUAL}

        def dept_split(p: str) -> dict[str, int]:
            parts = dict(zip(keys, split_int(tgt[p] - temps[p], [shares[k] for k in keys])))
            if temps[p]:
                parts["MNT"] += temps[p]
            return parts

        cur = dept_split("2024-12")
        for i, p in enumerate(ACTUAL):
            close = dept_split(p)
            base_h = max(1, round((6 + i % 4) * FTE_B[e] / 1480))  # seed og_fte hires 6 + i % 4, scaled by entity size
            hires = dict(zip(keys, split_int(base_h, [shares[k] for k in keys])))
            if temps[p] and not temps[ACTUAL[i - 1]]:
                hires["MNT"] += temps[p]
            tin = {k: 0 for k in keys}
            tout = {k: 0 for k in keys}
            if e in ("oe-ups", "oe-dwn") and i % 4 == 2:  # internal transfer operations -> maintenance
                tout["OPS"], tin["MNT"] = 1, 1
            for k in keys:
                exits = cur[k] + hires[k] + tin[k] - tout[k] - close[k]
                h = hires[k]
                if exits < 0:
                    h, exits = h - exits, 0
                paths.setdefault((f"ob-{e[3:]}", CC_NAME[k]), {})[p] = {"opening": cur[k], "hires": h, "exits": exits,
                                                                         "tin": tin[k], "tout": tout[k], "closing": close[k]}
            cur = close
    _ = r
    return paths


def build_qarnet() -> Company:
    tenant, ccy, src = "qarnet_energy_group", "AED", "QARNET_ERP (synthetic)"
    t = new_tables()
    ent_code = {e[0]: e[1] for e in QEG_ENTITIES}
    accounts = [
        ("gl-400000", "400000", "Revenue - hydrocarbon sales and tariffs", "PL", "revenue", "C"),
        ("gl-500000", "500000", "Cost of sales", "PL", "cogs", "D"),
        ("gl-610000", "610000", "Personnel costs", "PL", "personnel", "D"),
        ("gl-620000", "620000", "Operating, maintenance and services", "PL", "other_opex", "D"),
        ("gl-700000", "700000", "Depreciation, depletion and amortisation", "PL", "depreciation", "D"),
        ("gl-800000", "800000", "Finance costs", "PL", "interest", "D"),
        ("gl-900000", "900000", "Income tax", "PL", "tax", "D"),
        ("gl-100000", "100000", "Cash and bank", "BS", "cash", "D"),
        ("gl-110000", "110000", "Trade receivables", "BS", "ar", "D"),
        ("gl-120000", "120000", "Inventories - crude and products", "BS", "inventory", "D"),
        ("gl-150000", "150000", "Property, plant and equipment incl. oil and gas properties", "BS", "ppe", "D"),
        ("gl-130000", "130000", "Other receivables and prepayments", "BS", "other_assets", "D"),
        ("gl-135000", "135000", "Intercompany cash pool receivable", "BS", "other_assets", "D"),
        ("gl-200000", "200000", "Trade payables", "BS", "ap", "C"),
        ("gl-210000", "210000", "Accrued payroll and bonus", "BS", "accrued_payroll", "C"),
        ("gl-250000", "250000", "Term loan", "BS", "debt", "C"),
        ("gl-251000", "251000", "Revolving credit facility", "BS", "facility", "C"),
        ("gl-230000", "230000", "Other liabilities and provisions (incl. decommissioning)", "BS", "other_liabilities", "C"),
        ("gl-235000", "235000", "Intercompany cash pool payable", "BS", "other_liabilities", "C"),
        ("gl-300000", "300000", "Share capital", "BS", "equity", "C"),
        ("gl-310000", "310000", "Retained earnings incl. result for the year", "BS", "equity", "C"),
    ]
    slot_acct = {"cash": "gl-100000", "ar": "gl-110000", "inv": "gl-120000", "ppe": "gl-150000", "oth_a": "gl-130000",
                 "ic_r": "gl-135000", "ap": "gl-200000", "acc": "gl-210000", "debt": "gl-250000", "fac": "gl-251000",
                 "oth_l": "gl-230000", "ic_p": "gl-235000", "cap": "gl-300000", "ret": "gl-310000"}
    acct_line = {a[0]: a[4] for a in accounts}
    acct_code = {a[0]: a[1] for a in accounts}
    side = {a[0]: a[5] for a in accounts}
    t["erp_master.company"].add("QEG", "Qarnet Energy Group", "AED", "millions", 1, "Integrated oil & gas", "group", LABEL)
    for e in QEG_ENTITIES:
        t["erp_master.legal_entity"].add(e[0], e[1], e[2], "AED", e[3], e[4], e[5])
    bu_name = {"oe-ups": "Upstream", "oe-mid": "Midstream & Gas", "oe-dwn": "Refining", "oe-mkt": "Marketing & Trading", "oe-cor": "Corporate"}
    for e, *_x in QEG_ENTITIES:
        t["erp_master.business_unit"].add(f"ob-{e[3:]}", e, e[3:].upper(), bu_name[e], QEG_OWNER[e])
    for e, ccs in CC.items():
        for c in ccs:
            t["erp_master.cost_center"].add(f"occ-{e[3:]}-{c.lower()}", f"ob-{e[3:]}", f"{e[3:].upper()}-{c}", CC_NAME[c])
    for a in accounts:
        t["erp_master.gl_account"].add(*a)
    write_calendar(t)

    paths = qeg_driver_paths()
    led = Ledger(acct_line)
    vol_act, price_act = {}, {}
    main_cc = {e: (f"ob-{e[3:]}", f"occ-{e[3:]}-ops" if "OPS" in CC[e] else f"occ-{e[3:]}-gna") for e in CC}
    for i, p in enumerate(ACTUAL):
        v = {code: paths[code]["actual"][p] for code in paths}
        for e in CC:
            vol, price, rev, cos = qeg_gross(e, v, p)
            if rev:
                bu, cc = main_cc[e]
                led.add(p, e, bu, cc, "gl-400000", rev)
                led.add(p, e, bu, cc, "gl-500000", -cos)
                vol_act[(p, e)], price_act[(p, e)] = vol, price
    # ---- headcount and personnel (seed og_fte payroll, AED m with one decimal) -----------------------------------------
    fte = qeg_fte_paths(rng(tenant, "fte"))
    dept_meta = {(f"ob-{e[3:]}", CC_NAME[c]): (e, f"occ-{e[3:]}-{c.lower()}") for e in CC for c in CC[e]}
    cost: dict[tuple[str, str, str], Decimal] = {}
    for e in CC:
        tgt = qeg_fte_targets(e)
        keys = [(f"ob-{e[3:]}", CC_NAME[c]) for c in DEPT_SHARE[e]]
        for p in ACTUAL:
            pay_m = round(tgt[p] * COST_FTE[e] * (1.02 if e == "oe-ups" else 1.0) / (1.03 if p < "2026" else 1.0), 1)
            total = Decimal(str(pay_m)) * 1_000_000
            parts = split(total, [(fte[k][p]["opening"] + fte[k][p]["closing"]) / 2 for k in keys])
            for k, part in zip(keys, parts):
                cost[(p, *k)] = part
                led.add(p, e, k[0], dept_meta[k][1], "gl-610000", -part)
    hr_acc = build_hr_rows(t, fte, cost, dept_meta, QEG_BENEFITS_PCT, QEG_BONUS_PCT)
    open_acc = opening_accrual(fte, cost, dept_meta, QEG_BENEFITS_PCT, QEG_BONUS_PCT)
    # ---- other opex: seed opex per cost centre (AED m, one decimal) less the personnel booked there ------------------
    for i, p in enumerate(ACTUAL):
        for e, ccs in CC.items():
            for c, base in ccs.items():
                opx = Decimal(str(opex_actual(e, c, p, base, i))) * 1_000_000
                pers = cost[(p, f"ob-{e[3:]}", CC_NAME[c])]
                assert opx > pers, (e, c, p)
                led.add(p, e, f"ob-{e[3:]}", f"occ-{e[3:]}-{c.lower()}", "gl-620000", -(opx - pers))
    # ---- drivers --------------------------------------------------------------------------------------------------------
    r = rng(tenant, "drivers")
    units = {"oe-ups": ("bbl", "AED/bbl"), "oe-mid": ("mscf", "AED/mscf"), "oe-dwn": ("bbl", "AED/bbl"), "oe-mkt": ("bbl", "AED/bbl")}
    wc = {}
    for p in ACTUAL:
        for e in CC:
            if (p, e) in vol_act:
                t["ops.driver_actual"].add(p, e, "volume", vol_act[(p, e)], f"{units[e][0]}/month", "OPS_HISTORIAN (synthetic)")
                t["ops.driver_actual"].add(p, e, "price", price_act[(p, e)].quantize(Decimal("0.000001")), units[e][1],
                                           "QARNET_ERP billing (synthetic)")
            for code, _n, unit, ents in QEG_DRIVERS:
                if e in ents:
                    t["ops.driver_actual"].add(p, e, code, dec(paths[code]["actual"][p]), unit, "seed og_data (synthetic)")
            dso, dio, dpo = QEG_WC[e]
            wc[(p, e)] = (round(dso + (r.uniform(-1.5, 1.5) if dso else 0), 1), round(dio + (r.uniform(-1.0, 1.0) if dio else 0), 1),
                          round(dpo + r.uniform(-1.5, 1.5), 1))
            for code, v in zip(("dso_days", "dio_days", "dpo_days"), wc[(p, e)]):
                t["ops.driver_actual"].add(p, e, code, dec(v), "days", "QARNET_ERP AR/AP ageing (synthetic)")
    # ---- capex (og_data og_capex actual) and balance sheets -----------------------------------------------------------
    capex = {(p, e): Decimal(str(round(b * (1 + wig(i, 0.08, 3)), 1))) * 1_000_000 for i, p in enumerate(ACTUAL) for e, b in CAPEX_B.items()}
    open_ = {}
    for e, o in QEG_OPEN.items():
        ppe_cut = Decimal(DA[e]) * 1_000_000 * 12 / Decimal("0.07")
        ppe0 = ppe_cut - sum((capex[(p, e)] for p in ACTUAL), D0) + Decimal(DA[e]) * 1_000_000 * len(ACTUAL)
        open_[e] = {**o, "ppe": q(ppe0)}
    cfg = {"tenant": tenant, "entities": [e[0] for e in QEG_ENTITIES], "parent": "oe-cor", "open": open_,
           "dso": {k: v[0] for k, v in wc.items()}, "dio": {k: v[1] for k, v in wc.items()}, "dpo": {k: v[2] for k, v in wc.items()},
           "capex": capex, "dep_mode": "fixed", "dep_fixed": {e: Decimal(v) * 1_000_000 for e, v in DA.items()}, "tax_rate": 0.09,
           "debt0": 13_500_000_000, "debt_rate": 5.25, "repayment": Decimal(50_000_000),
           "fac0": 1_500_000_000, "fac_rate": 5.75, "fac_events": {"2025-03": -1_500_000_000},
           "dividends": {"2025-03": 6_000e6, "2025-06": 6_500e6, "2025-09": 6_500e6, "2025-12": 6_500e6,
                         "2026-03": 6_000e6, "2026-04": 2_000e6, "2026-06": 5_000e6, "2026-09": 5_500e6},
           "working_cash": {"oe-ups": 800e6, "oe-mid": 300e6, "oe-dwn": 500e6, "oe-mkt": 300e6},
           "acct": {"dep": "gl-700000", "int": "gl-800000", "tax": "gl-900000"},
           "dep_cc": main_cc, "int_cc": ("ob-cor", "occ-cor-gna")}
    trial = roll_forward(cfg, led, hr_acc, open_acc, D0)
    gap = Decimal("9500000000.00") - sum((trial["bs"][("2025-12", e)]["cash"] for e in cfg["entities"]), D0)  # og_data og_cash
    rf = roll_forward(cfg, led, hr_acc, open_acc, gap)
    for k, v in rf["extra"].items():
        led.add(*k, v)
    write_ledger(t, led, ent_code, ccy, src)
    write_bs(t, rf["bs"], ent_code, slot_acct, acct_code, side, ccy, src)
    # ---- treasury, fx, external series -----------------------------------------------------------------------------------
    t["treasury.debt_facility"].add("TL-QEG-2022", "oe-cor", "TL", Decimal(13_500_000_000), rf["bs"][(CUTOFF, "oe-cor")]["debt"],
                                    dec(5.25), date(2034, 12, 31), Decimal(50_000_000), p_end(CUTOFF), "Bank club (fictional)")
    t["treasury.debt_facility"].add("RCF-QEG-2024", "oe-cor", "RCF", Decimal(2_500_000_000), rf["bs"][(CUTOFF, "oe-cor")]["fac"],
                                    dec(5.75), date(2028, 9, 30), D0, p_end(CUTOFF), "Bank club (fictional)")
    cpi = 100.0
    for i, p in enumerate(ACTUAL):
        t["treasury.fx_rate"].add(p_end(p), "USD", "AED", FX, "AED/USD peg (seed policy op-fx)")
        cpi = cpi * (1 + 0.0016 + (0.0008 if mnum(p) in (6, 7, 8) else 0.0)) if i else 100.0
        t["market.external_series"].add("BRENT_SYN", "Brent-like crude benchmark, monthly average (SYNTHETIC)", "USD/bbl", p,
                                        dec(paths["brent"]["actual"][p]), p_end(p), "SYNTHETIC - seed og_data path, not real market data")
        t["market.external_series"].add("CPI_AE_SYN", "UAE-like consumer price index, 2025-01 = 100 (SYNTHETIC)", "index", p,
                                        dec(round(cpi, 2)), on(PERIODS[PERIODS.index(p) + 1], 10), "SYNTHETIC - not official statistics")
    qeg_positions(t, fte, rng(tenant, "positions"))
    budget_lines, budget_drivers = qeg_budget(paths, ent_code)
    proc = qeg_commitments(t, led, budget_lines, rng(tenant, "commitments"))
    plan, opening = qeg_plan(paths, fte, rf, led, wc, budget_lines, budget_drivers, cost)
    facts = {"ledger": led, "rf": rf, "proc": proc, "entities": cfg["entities"], "parent": "oe-cor"}
    return Company(tenant, t, plan, opening, facts)


def qeg_positions(t: dict[str, Table], fte: dict, r: random.Random) -> None:
    rows = t["hr_core.headcount_monthly"].dicts()
    grades = [("G06", 0.75, 0.30), ("G08", 0.95, 0.40), ("G10", 1.25, 0.22), ("G12", 1.8, 0.08)]
    titles = {"Operations": "Operations technician", "Maintenance": "Maintenance technician", "Health, safety & environment": "HSE specialist",
              "General & admin": "Administration specialist", "IT & digital": "IT engineer"}
    n = 0
    for (bu, dept), _path in fte.items():
        e = "oe-" + bu[3:]
        x = next(x for x in rows if x["period_key"] == CUTOFF and x["bu_id"] == bu and x["department"] == dept)
        filled = int(x["fte_closing"])
        annual = (x["payroll_cost"] + x["benefits_cost"]) * 12
        counts = split_int(filled, [g[2] for g in grades])
        specs = [(g[0], g[1]) for g, c in zip(grades, counts) for _ in range(c)]
        parts = split(annual, [s[1] * (1 + r.uniform(-0.04, 0.04)) for s in specs])
        for (grade, _f), c in zip(specs, parts):
            n += 1
            title = titles[dept] if grade != "G12" else f"{dept} manager"
            t["hr_core.position"].add(f"POS-QEG-{n:05d}", e, bu, dept, title, grade, Decimal("1.00"), "FILLED", c,
                                      date(2006 + r.randrange(20), 1 + r.randrange(12), 1), None)
        avg = annual / filled
        vac = FTE_B[e] - qeg_fte_targets(e)[CUTOFF]
        share = DEPT_SHARE[e][next(k for k, v in CC_NAME.items() if v == dept)]
        n_vac = round(vac * share)
        for j in range(n_vac):
            n += 1
            st = "OPEN" if j % 3 == 0 else "APPROVED_VAC"
            t["hr_core.position"].add(f"POS-QEG-{n:05d}", e, bu, dept, titles[dept], "G08", Decimal("1.00"), st, q(avg),
                                      date(2027, 1 + (j % 6), 1), "Budget FTE (seed og_fte) not yet filled")
        if dept == "Maintenance" and e == "oe-dwn":
            for j in range(12):  # deliberate M6 case: fixed-term turnaround staff left in June 2026, positions still 'filled'
                n += 1
                t["hr_core.position"].add(f"POS-QEG-{n:05d}", e, bu, dept, "Turnaround technician (fixed-term)", "G08",
                                          Decimal("1.00"), "FILLED", q(avg), date(2026, 4, 1),
                                          "INCONSISTENT (deliberate demo case): contract ended June 2026, position not closed; "
                                          "filled positions exceed headcount by 12 FTE")
        if dept == "IT & digital" and e == "oe-cor":
            for _j in range(2):
                n += 1
                t["hr_core.position"].add(f"POS-QEG-{n:05d}", e, bu, dept, "IT engineer", "G08", Decimal("1.00"), "FROZEN",
                                          q(avg), date(2026, 9, 1), "Frozen pending the licence true-up review (synthetic)")


def qeg_budget(paths: dict, ent_code: dict) -> tuple[list[dict], list[dict]]:
    """FY2026 approved budget (seed og_fact kind 'budget'), AED, monthly by entity / unit / cost centre / account."""
    out: list[dict[str, Any]] = []
    drivers: list[dict[str, Any]] = []
    lines_of = {"gl-400000": "revenue", "gl-500000": "cogs", "gl-610000": "personnel", "gl-620000": "other_opex",
                "gl-700000": "depreciation", "gl-800000": "interest", "gl-900000": "tax"}

    def put(e: str, cc: str, a: str, p: str, amt: Any) -> None:
        out.append({"entity_id": e, "bu_id": f"ob-{e[3:]}", "cost_center_id": cc, "account_id": a, "line": lines_of[a], "period": p,
                    "amount": money(amt), "owner_email": QEG_OWNER[e]})

    for p in P26:
        v = {code: paths[code]["budget"][p] for code in paths}
        for e, ccs in CC.items():
            main = f"occ-{e[3:]}-ops" if "OPS" in ccs else f"occ-{e[3:]}-gna"
            vol, price, rev, cos = qeg_gross(e, v, p)
            pbt = D0
            if rev:
                put(e, main, "gl-400000", p, rev)
                put(e, main, "gl-500000", p, -cos)
                drivers.append({"entity_id": e, "driver_id": "volume", "period": p, "value": float(vol)})
                drivers.append({"entity_id": e, "driver_id": "price", "period": p, "value": float(price)})
                pbt += rev - cos
            pay = Decimal(str(round(FTE_B[e] * COST_FTE[e], 1))) * 1_000_000  # og_fte budget payroll
            pers = dict(zip(ccs, split(pay, [DEPT_SHARE[e][c] for c in ccs])))
            for c, base in ccs.items():
                b = base + (60 if (e == "oe-dwn" and c == "MNT" and p == "2026-05") else 0)
                cc = f"occ-{e[3:]}-{c.lower()}"
                put(e, cc, "gl-610000", p, -pers[c])
                put(e, cc, "gl-620000", p, -(Decimal(b) * 1_000_000 - pers[c]))
                pbt -= Decimal(b) * 1_000_000
            put(e, main, "gl-700000", p, -Decimal(DA[e]) * 1_000_000)
            pbt -= Decimal(DA[e]) * 1_000_000
            if e == "oe-cor":
                put(e, main, "gl-800000", p, -Decimal(60_000_000))  # og_data FIN -60 a month
                pbt -= Decimal(60_000_000)
            if pbt > 0:
                put(e, main, "gl-900000", p, -q(pbt * Decimal("0.09")))
    return out, drivers


def qeg_commitments(t: dict[str, Table], led: Ledger, plan_lines: list[dict], r: random.Random) -> Procurement:
    ent_code = {e[0]: e[1] for e in QEG_ENTITIES}
    meta = {}
    for e, ccs in CC.items():
        for c in ccs:
            code = f"BC-{e[3:].upper()}-{c}-620000"
            cc = f"occ-{e[3:]}-{c.lower()}"
            meta[code] = (e, cc, "gl-620000")
            t["erp_master.budget_code"].add(code, cc, "gl-620000", f"{CC_NAME[c]} services and materials, {e[3:].upper()}")
    proc = Procurement(t, "Q", ent_code, meta)
    req = {cc: QEG_OWNER[e] for _code, (e, cc, _a) in meta.items()}
    m = 1_000_000
    # og_data.og_commitment: open orders and contracts at the cutoff (AED m), not yet received
    seed = [("BC-DWN-MNT-620000", "Hydrocracker spares (seed ocm-po-1)", 38.0, "Dune Valve & Spares (fictional)"),
            ("BC-UPS-MNT-620000", "Compressor overhaul (seed ocm-po-2)", 42.5, "Sandline Rotating Equipment (fictional)"),
            ("BC-UPS-OPS-620000", "Well services contract (seed ocm-po-3)", 96.0, "Oasis Well Services (fictional)"),
            ("BC-COR-IT-620000", "Planning software licences (seed ocm-po-4)", 12.0, "Mirage Data Systems (fictional)"),
            ("BC-MID-OPS-620000", "Gas plant chemicals (seed ocm-po-5)", 14.0, "Falcon Bay Chemicals (fictional)"),
            ("BC-DWN-OPS-620000", "Catalyst replacement (seed ocm-po-6)", 22.0, "Crescent Catalyst Services (fictional)"),
            ("BC-COR-GNA-620000", "Audit and advisory (seed ocm-po-7)", 9.5, "Pearl Coast Engineering (fictional)"),
            ("BC-MKT-OPS-620000", "Terminal throughput fees (seed ocm-po-8)", 6.0, "Harbourgate Terminals (fictional)")]
    for k, (code, text, amt, sup) in enumerate(seed):
        pr_no = proc.pr(code, amt * m, date(2026, 9, 14 + k), req[meta[code][1]], text)
        proc.po(pr_no, sup, date(2026, 9, 21 + k), text)
    # edge cases (synthetic)
    pr = proc.pr("BC-MID-OPS-620000", 3.2 * m, date(2026, 7, 1), req["occ-mid-ops"], "Amine top-up, July")
    po = proc.po(pr, "Falcon Bay Chemicals (fictional)", date(2026, 7, 3), "Amine top-up, July")
    proc.gr(po, 3.2 * m, date(2026, 7, 14))
    proc.invoice(po, 3.2 * m, date(2026, 7, 21), ref="FBC-26-0714")
    proc.invoice(po, 3.2 * m, date(2026, 7, 29), ref="FBC-26-0714")  # duplicate invoice matched to the same PO line
    pr = proc.pr("BC-UPS-MNT-620000", 8.0 * m, date(2026, 8, 2), req["occ-ups-mnt"], "Valve spares, North Field")
    po = proc.po(pr, "Dune Valve & Spares (fictional)", date(2026, 8, 4), "Valve spares, North Field")
    proc.gr(po, 5.0 * m, date(2026, 8, 18))  # partial receipt
    proc.invoice(po, 5.0 * m, date(2026, 8, 25))
    pr = proc.pr("BC-DWN-OPS-620000", 2.6 * m, date(2026, 6, 2), req["occ-dwn-ops"], "Tank cleaning, unit 3")
    po = proc.po(pr, "Saltmarsh Logistics (fictional)", date(2026, 6, 4), "Tank cleaning, unit 3")
    g1 = proc.gr(po, 2.6 * m, date(2026, 6, 11))
    proc.gr(po, -2.6 * m, date(2026, 6, 13), reversal_of=g1)  # receipt reversed
    proc.gr(po, 2.6 * m, date(2026, 6, 20))
    proc.invoice(po, 2.6 * m, date(2026, 6, 26))
    pr = proc.pr("BC-COR-GNA-620000", 1.4 * m, date(2026, 5, 4), req["occ-cor-gna"], "Tax advisory, Q2")
    po = proc.po(pr, "Pearl Coast Engineering (fictional)", date(2026, 5, 6), "Tax advisory, Q2")
    proc.gr(po, 1.4 * m, date(2026, 5, 15))
    proc.invoice(po, 1.4 * m, date(2026, 5, 20), ref="PCE-5512", status="REVERSED")  # reversed, then re-posted
    proc.invoice(po, 1.4 * m, date(2026, 5, 27), ref="PCE-5512-R")
    proc.pr("BC-MKT-OPS-620000", 0.9 * m, date(2026, 9, 8), req["occ-mkt-ops"], "Bunker survey", status="CNL")  # cancelled PR
    proc.invoice(None, 0.35 * m, date(2026, 10, 6), vendor="Municipal utilities (fictional)", ref="MU-2026-10-77", entity="oe-cor",
                 cell=("occ-cor-gna", "gl-620000"))  # invoice without a PO
    pr = proc.pr("BC-UPS-OPS-620000", 6.0 * m, date(2026, 4, 1), req["occ-ups-ops"], "Workover rig days, April")
    po = proc.po(pr, "Oasis Well Services (fictional)", date(2026, 4, 3), "Workover rig days, April")
    proc.gr(po, 6.0 * m, date(2026, 4, 20))
    proc.invoice(po, 6.75 * m, date(2026, 4, 27))  # over-invoiced: extra rig days not on the order
    targets = ("BC-DWN-MNT-620000", "BC-COR-IT-620000")
    synth_chains(proc, [c for c in meta if c not in targets], led, r, QEG_SUPPLIERS, req, 50_000, (3, 6))
    # availability: Refining maintenance overspent by the 2026 turnaround (seed oev-4), Corporate IT near exhausted (true-up)
    fy, act, oc, av = availability(proc, plan_lines, led, "BC-DWN-MNT-620000")
    if av > fy * Decimal("-0.05"):
        size_to_availability(proc, plan_lines, led, "BC-DWN-MNT-620000", Decimal("-0.08"), "Dune Valve & Spares (fictional)",
                             "Turnaround close-out works", req["occ-dwn-mnt"], 50_000)
    size_to_availability(proc, plan_lines, led, "BC-COR-IT-620000", Decimal("0.03"), "Mirage Data Systems (fictional)",
                         "Licence true-up, Q4 named users", req["occ-cor-it"], 50_000)
    proc.write()
    return proc


def qeg_plan(paths: dict, fte: dict, rf: dict, led: Ledger, wc: dict, budget_lines: list[dict], budget_drivers: list[dict],
             cost: dict) -> tuple[dict[str, Any], dict[str, Any]]:
    ents = [e[0] for e in QEG_ENTITIES]
    drivers: list[dict[str, Any]] = []

    def drv(did: str, name: str, section: str, unit: str, e: str | None, role: str, lo: float, hi: float, exposure: str,
            source: str, values: dict[str, float], engine: bool = True) -> None:
        drivers.append({"driver_id": did, "name": name, "section": section, "unit": unit, "entity_id": e, "owner_role": role,
                        "min": lo, "max": hi, "exposure": exposure, "source": source, "engine_input": engine,
                        "values": {p: values[p] for p in FORWARD}})

    fc = {p: {code: paths[code]["fc_r4"][p] for code in paths} for p in FORWARD}
    # ---- workforce plan first: other opex = seed opex forecast less the planned personnel -------------------------------
    r = rng("qarnet_energy_group", "workforce_plan")
    wf_rows = []
    pers_fc: dict[tuple[str, str], float] = {}
    for (bu, dept), path in fte.items():
        e = "oe-" + bu[3:]
        oct_ = path[CUTOFF]
        salary = float(cost[(CUTOFF, bu, dept)]) / ((oct_["opening"] + oct_["closing"]) / 2) / (1 + QEG_BENEFITS_PCT / 100 + QEG_BONUS_PCT / 100)
        cur = oct_["closing"]
        grow = 1 if dept in ("Operations", "Maintenance") and e in ("oe-ups", "oe-dwn") else 0
        for p in FORWARD:
            ex = r.choice((0, 1, 1, 2)) if cur > 40 else r.choice((0, 0, 1))
            hires = ex + (grow if p <= "2027-06" else 0)
            closing = cur + hires - ex
            cpf = round(salary * (1.03 if p >= "2027-01" else 1.0), 2)
            wf_rows.append({"entity_id": e, "bu_id": bu, "department": dept, "period": p, "hires": hires, "exits": ex,
                            "transfers_in": 0, "transfers_out": 0, "cost_per_fte_month": cpf,
                            "benefits_pct": QEG_BENEFITS_PCT, "bonus_pct": QEG_BONUS_PCT})
            pers_fc[(e, p)] = pers_fc.get((e, p), 0.0) + (cur + closing) / 2 * cpf * (1 + QEG_BENEFITS_PCT / 100 + QEG_BONUS_PCT / 100)
            cur = closing
    for e in ents:
        vols, prices, cpct, oth = {}, {}, {}, {}
        for p in FORWARD:
            vol, price, rev, cos = qeg_gross(e, fc[p], p)
            vols[p], prices[p] = float(vol), round(float(price), 6)
            cpct[p] = round(float(cos / rev * 100), 6) if rev else 0.0
            opx = sum(round(b * (1.04 if (e == "oe-ups" and c == "OPS") else 1.0) + (6 if (e == "oe-cor" and c == "IT") else 0), 1)
                      for c, b in CC[e].items()) * 1_000_000  # og_data fc_r4 opex
            oth[p] = round(opx - pers_fc[(e, p)], 2)
        if e == "oe-cor":
            drv("revenue", "Revenue", "revenue", "AED/month", e, "budget_owner", 0.0, 0.0, "revenue", "No external revenue",
                {p: 0.0 for p in FORWARD})
        else:
            vu, pu = {"oe-ups": ("bbl", "AED/bbl"), "oe-mid": ("mscf", "AED/mscf"), "oe-dwn": ("bbl", "AED/bbl"),
                      "oe-mkt": ("bbl", "AED/bbl")}[e]
            src = {"oe-ups": "ups_prod kbbl/d x days x 1000; price (Brent + ups_disc) x 3.6725",
                   "oe-mid": "gas_vol mmscf/d x days x 1000; price = gas_tariff",
                   "oe-dwn": "ref_thr kbbl/d x days x 1000; price (Brent + ref_crack) x 3.6725",
                   "oe-mkt": "mkt_vol kbbl/d x days x 1000; price (Brent + 3) x 3.6725"}[e]
            drv("volume", "Volume sold", "revenue", f"{vu}/month", e, "budget_owner", round(min(vols.values()) * 0.85),
                round(max(vols.values()) * 1.1), "revenue", f"seed og_data forecast round 4 (Oct 2027 = Sep 2027): {src}", vols)
            drv("price", "Realised price", "revenue", pu, e, "budget_owner", round(min(prices.values()) * 0.6, 2),
                round(max(prices.values()) * 1.3, 2), "revenue", f"seed og_data forecast round 4: {src}", prices)
        drv("cogs_pct", "Cost of sales, share of revenue", "cost_inflation", "%", e, "budget_owner", 0.0, 100.0, "cogs",
            "seed og_data cost of sales over revenue (lifting cost, processing cost, crude at Brent)", cpct)
        drv("other_opex", "Other operating cost per month", "cost_inflation", "AED/month", e, "budget_owner",
            round(min(oth.values()) * 0.8, -6), round(max(oth.values()) * 1.25, -6), "other_opex",
            "seed og_data forecast opex per cost centre less the planned personnel cost", oth)
        drv("inflation_pct", "Cost inflation on other opex (annual)", "cost_inflation", "%", e, "fpa_analyst", 0.0, 6.0, "other_opex",
            "Held at 0: the seed's forecast opex is nominal", {p: 0.0 for p in FORWARD})
        for i, (code, name) in enumerate((("dso_days", "Days sales outstanding"), ("dio_days", "Days inventory outstanding"),
                                          ("dpo_days", "Days payables outstanding"))):
            v = round(sum(wc[(p, e)][i] for p in ACTUAL[-3:]) / 3, 1)
            drv(code, name, "working_capital", "days", e, "treasury", max(0.0, round(v - 10)), round(v + 20), "cash",
                "Average of Aug-Oct 2026 actuals (driver_actual)", {p: v for p in FORWARD})
        rep = 50_000_000.0 if e == "oe-cor" else 0.0
        drv("scheduled_repayment", "Scheduled term-loan repayment", "capital_financing", "AED/month", e, "treasury", 0.0, rep * 2,
            "cash", "Term loan TL-QEG-2022 amortisation" if rep else "No term debt in this entity", {p: rep for p in FORWARD})
    for code, name, unit, owners in QEG_DRIVERS:
        drv(code, name, "operations", unit, owners[0] if len(owners) == 1 else None, "budget_owner",
            round(min(fc[p][code] for p in FORWARD) * 0.7, 2), round(max(fc[p][code] for p in FORWARD) * 1.3, 2),
            "revenue", "seed og_data forecast round 4 (Oct 2027 = Sep 2027)", {p: fc[p][code] for p in FORWARD}, engine=False)
    # ---- capex plan (og_data og_capex fc_r4 formula: index from Oct 2026) -------------------------------------------------
    capex_plan = []
    labels = {"oe-ups": "Upstream drilling and sustaining capex", "oe-mid": "Gas plant sustaining capex",
              "oe-dwn": "Refinery sustaining capex", "oe-mkt": "Terminal and retail network capex", "oe-cor": "Corporate IT and facilities"}
    fc_periods = ["2026-10"] + FORWARD
    for e, b in CAPEX_B.items():
        for i, p in enumerate(fc_periods):
            if p in FORWARD:
                capex_plan.append({"entity_id": e, "period": p, "amount": round(b * (1 + wig(i, 0.08, 3)), 1) * 1e6,
                                   "project": labels[e], "status": "approved"})
    # ---- budgets: FY2026 approved (seed budget) and FY2027 draft (seed og_plan27, EBITDA level) --------------------------
    plan27 = [("oe-ups", 26800, 25900, "submitted"), ("oe-mid", 2050, 2010, "submitted"), ("oe-dwn", 1500, 1180, "returned"),
              ("oe-mkt", 520, 540, "submitted"), ("oe-cor", -1000, -1080, "in_progress")]
    budgets = [
        {"plan_id": "FY2026-approved", "fiscal_year": 2026, "status": "approved", "approved_by": "khalid.alsuwaidi@qarnet.example",
         "approved_on": "2025-12-12", "source": "seed og_data og_fact kind 'budget' and og_budget_version obv-3",
         "lines": budget_lines, "budget_drivers": budget_drivers},
        {"plan_id": "FY2027-draft", "fiscal_year": 2027, "status": "draft",
         "source": "seed og_data og_plan27 (top-down and bottom-up EBITDA per entity, AED m)",
         "targets": [{"bu_id": f"ob-{e[3:]}", "line": "ebitda", "amount": float(td) * 1e6, "owner_email": "khalid.alsuwaidi@qarnet.example"}
                     for e, td, _bu, _s in plan27],
         "submissions": [{"bu_id": f"ob-{e[3:]}", "owner_email": QEG_OWNER[e], "state": st, "due": "2026-11-10",
                          "submitted_on": "2026-11-04" if st in ("submitted", "returned") else None,
                          "submitted_amount": float(bu_) * 1e6 if st != "in_progress" else None, "line": "ebitda"}
                         for e, _td, bu_, st in plan27],
         "lines": []},
    ]
    policies = {
        "cash_floor": 6_000_000_000.0, "cash_floor_scope": "group", "treasury_entity_id": "oe-cor",
        "tax_rate": 0.09, "depreciation_rate_annual": 0.07, "facility_limit": 2_500_000_000.0, "facility_rate_pct": 5.75,
        "debt_rate_pct": 5.25, "materiality_pct": 5.0, "materiality_abs": 25_000_000.0, "pr_reserves_budget": True,
        "dividend_schedule": {"2026-12": 6_500_000_000.0, "2027-03": 7_000_000_000.0, "2027-06": 7_000_000_000.0,
                              "2027-09": 7_000_000_000.0},
        "dividend_entity_id": "oe-cor", "auto_repay_facility": True, "bonus_payment_month": 3, "net_debt_to_ebitda_max": 2.5,
        "fx_peg_aed_per_usd": 3.6725,
        "units": {"tax_rate": "fraction", "depreciation_rate_annual": "fraction", "facility_rate_pct": "percent",
                  "debt_rate_pct": "percent", "materiality_pct": "percent", "amounts": "AED"},
        "sources": {"cash_floor": "seed og_policy op-floor 6,000 AED m", "materiality_abs": "seed og_policy op-mat 25 AED m",
                    "materiality_pct": "synthetic", "tax_rate": "seed og_policy op-tax 9% (sample)",
                    "fx_peg_aed_per_usd": "seed og_policy op-fx", "depreciation_rate_annual": "SAMPLE ASSUMPTION, set so the "
                    "policy depreciation equals the seed's monthly D&A at the cutoff", "facility": "synthetic revolver RCF-QEG-2024",
                    "dividend_schedule": "synthetic quarterly dividends to the shareholder"},
    }
    presets = [
        {"name": "Base", "description": "Forecast round 4 drivers (seed og_data fc_r4)", "deltas": []},
        {"name": "Upside", "description": "Brent about 8% higher from January 2027 (upstream realised price)", "deltas": [
            {"driver_id": "price", "entity_id": "oe-ups", "period_from": "2027-01", "pct_change": 8.0, "reason": "Brent recovers to about 80 USD/bbl"},
            {"driver_id": "cogs_pct", "entity_id": "oe-ups", "period_from": "2027-01", "abs_change": -0.9,
             "reason": "Lifting cost per barrel unchanged while the price rises"}]},
        {"name": "Downside", "description": "Brent near 52 USD/bbl and the OPEC+ quota cut extended (seed risk oro-1): breaches "
         "the minimum cash of 6,000 m", "deltas": [
            {"driver_id": "price", "entity_id": "oe-ups", "period_from": "2026-11", "pct_change": -30.0, "reason": "Brent falls to about 52 USD/bbl"},
            {"driver_id": "volume", "entity_id": "oe-ups", "period_from": "2026-11", "pct_change": -5.0, "reason": "OPEC+ quota cut extended"},
            {"driver_id": "cogs_pct", "entity_id": "oe-ups", "period_from": "2026-11", "abs_change": 5.5,
             "reason": "Lifting cost per barrel unchanged while the price falls"}]},
    ]
    people = [{"email": em, "name": nm, "title": ti, "roles": ro, "scope": sc, "source": so} for em, nm, ti, ro, sc, so in QEG_PEOPLE]
    projects = [
        {"template": "W01", "title": "FY2027 budget", "status": "active", "owner_email": "hessa.almansoori@qarnet.example",
         "entity_id": None, "bu_id": None, "fiscal_year": 2027, "current_step": "Review & challenge", "blocked_reason": None,
         "source": "seed og_plan27: Refining challenged, Corporate in progress"},
        {"template": "W02", "title": "R5 rolling forecast", "status": "active", "owner_email": "priya.raman@qarnet.example",
         "entity_id": None, "bu_id": None, "fiscal_year": 2026, "current_step": "Collect submissions", "blocked_reason": None,
         "source": "seed og_round_item R5 (Marketing & Trading submission missing)"},
        {"template": "W05", "title": "Refinery turnaround 2027", "status": "active", "owner_email": "rashid.alnuaimi@qarnet.example",
         "entity_id": "oe-dwn", "bu_id": "ob-dwn", "fiscal_year": 2027, "current_step": "Support business case", "blocked_reason": None,
         "source": "seed og_plan27 note 'turnaround in 2027 Q3' and the 2026 turnaround overspend (oev-4)"},
    ]
    plan = plan_envelope("qarnet_energy_group", "Qarnet Energy Group", "AED", "millions", policies, drivers, wf_rows, budgets,
                         capex_plan, presets, people, projects,
                         eliminations=[{"rule_id": "ic-cash-pool", "kind": "intercompany_balance", "asset_account_id": "gl-135000",
                                        "liability_account_id": "gl-235000", "lines": ["other_assets", "other_liabilities"],
                                        "description": "Cash-pool balances between Qarnet Corporate and the operating "
                                        "entities net to zero for the group"}])
    return plan, opening_for(rf, ents, "oe-cor", None, fte)


# ========================================================================================= reference projection
def project(plan: dict[str, Any], opening: dict[str, Any], preset: str = "Base") -> dict[str, Any]:
    """A small re-implementation of DESIGN 5.1 used to check the fixtures (the module's engine is the real one): the
    entities' P&L and working capital from the forward drivers, financing at group level (the cash pool) with the
    revolver drawn to the floor and repaid above it."""
    pol = plan["policies"]
    vals = {(d["driver_id"], d["entity_id"]): dict(d["values"]) for d in plan["drivers"] if d.get("engine_input")}
    pr = next(x for x in plan["scenario_presets"] if x["name"] == preset)
    for dl in pr.get("deltas", []):
        for (did, e), series in vals.items():
            if did != dl["driver_id"] or (dl.get("entity_id") and dl["entity_id"] != e):
                continue
            for p in series:
                if p >= dl["period_from"]:
                    if "pct_change" in dl:
                        series[p] = series[p] * (1 + dl["pct_change"] / 100)
                    elif "abs_change" in dl:
                        series[p] = series[p] + dl["abs_change"]
                    else:
                        series[p] = dl["new_value"]
    capex: dict[tuple[str, str], float] = {}
    for c in plan["capex_plan"] + pr.get("capex_deltas", []):
        capex[(c["entity_id"], c["period"])] = capex.get((c["entity_id"], c["period"]), 0.0) + c["amount"]
    wf: dict[tuple[str, str], list[dict]] = {}
    for w in plan["workforce_plan"]:
        wf.setdefault((w["entity_id"], w["period"]), []).append(w)
    fte_now = {k: float(v) for k, v in opening["fte"].items()}
    ents = list(opening["bs"])
    st = {e: dict(opening["bs"][e]) for e in ents}
    parent = opening["parent"]
    cash = sum(st[e]["cash"] for e in ents)
    fac = st[parent]["facility"]
    debt = st[parent]["debt"]
    floor, limit = pol["cash_floor"], pol["facility_limit"]
    out = {"cash": {}, "facility": {}, "shortfall": {}, "ebitda": 0.0, "net_profit": 0.0}
    for k, p in enumerate(FORWARD):
        dd = days(p)
        cfo_cfi = 0.0
        for e in ents:
            s = st[e]
            g = {did: vals[(did, e)][p] for (did, ee) in vals if ee == e}
            rev = g["volume"] * g["price"] if "volume" in g else g.get("revenue", 0.0)
            cogs = rev * g["cogs_pct"] / 100
            oth = g["other_opex"] * (1 + g["inflation_pct"] / 100) ** ((k + 1) / 12)
            pers = bonus = paid = 0.0
            for w in wf.get((e, p), []):
                key = (w["bu_id"], w["department"])
                o = fte_now.get(key, 0.0)
                c = o + w["hires"] - w["exits"] + w["transfers_in"] - w["transfers_out"]
                fte_now[key] = c
                sal = (o + c) / 2 * w["cost_per_fte_month"]
                pers += sal * (1 + w["benefits_pct"] / 100)
                bonus += sal * w["bonus_pct"] / 100
            if mnum(p) == pol["bonus_payment_month"]:
                paid = s["accrued_payroll"]
            cx = capex.get((e, p), 0.0)
            dep = (s["ppe"] + cx / 2) * pol["depreciation_rate_annual"] / 12
            intr = (debt * pol["debt_rate_pct"] / 1200 + fac * pol["facility_rate_pct"] / 1200) if e == parent else 0.0
            ebitda = rev - cogs - pers - bonus - oth
            pbt = ebitda - dep - intr
            tax = max(0.0, pbt) * pol["tax_rate"]
            ar = rev * g["dso_days"] / dd
            inv = cogs * g["dio_days"] / dd
            purchases = inv - s["inventory"] + cogs
            ap = purchases * g["dpo_days"] / dd
            cfo = (s["ar"] + rev - ar) - (s["ap"] + purchases - ap) - (pers + paid) - oth - intr - tax
            cfo_cfi += cfo - cx
            s.update({"ar": ar, "inventory": inv, "ap": ap, "ppe": s["ppe"] + cx - dep,
                      "accrued_payroll": s["accrued_payroll"] + bonus - paid})
            out["ebitda"] += ebitda
            out["net_profit"] += pbt - tax
        rep = sum(vals[("scheduled_repayment", e)][p] for e in ents)
        div = pol["dividend_schedule"].get(p, 0.0)
        debt -= rep
        cbf = cash + cfo_cfi - rep - div
        draw = min(max(0.0, floor - cbf), limit - fac)
        repay = min(fac, max(0.0, cbf - floor)) if pol["auto_repay_facility"] else 0.0
        fac += draw - repay
        cash = cbf + draw - repay
        out["cash"][p], out["facility"][p], out["shortfall"][p] = cash, fac, max(0.0, floor - cash)
    out["min_cash"] = min(out["cash"].values())
    out["breach"] = [p for p, v in out["cash"].items() if v < floor - 0.01]
    return out


# ================================================================================================ checks and output
def checks(c: Company) -> dict[str, Any]:
    """The in-memory versions of the README's SQL checks (asserted by the tests, printed by --summary)."""
    t = c.tables
    res: dict[str, Any] = {}
    bs = t["erp_gl.balance_snapshot"].rows
    acct = {r[0]: r for r in t["erp_master.gl_account"].rows}
    sums: dict[tuple[str, str], Decimal] = {}
    for _sid, p, e, a, dc, *_x in bs:
        sums[(p, e)] = sums.get((p, e), D0) + dc
    res["bs_entity_months"] = len(sums)
    res["bs_unbalanced"] = sum(1 for v in sums.values() if v != 0)
    hc = t["hr_core.headcount_monthly"].dicts()
    res["hc_rows"] = len(hc)
    res["hc_rollforward_breaks"] = sum(1 for x in hc if x["fte_opening"] + x["hires"] - x["exits"] + x["transfers_in"]
                                       - x["transfers_out"] != x["fte_closing"])
    by = {(x["period_key"], x["bu_id"], x["department"]): x for x in hc}
    res["hc_chain_breaks"] = sum(1 for (p, b, d), x in by.items() if p != ACTUAL[0]
                                 and by.get((ACTUAL[ACTUAL.index(p) - 1], b, d), {"fte_closing": x["fte_opening"]})["fte_closing"] != x["fte_opening"])
    gl_pers: dict[tuple[str, str], Decimal] = {}
    for _j, _n, p, _d, _e, bu, _cc, a, amt, *_x in t["erp_gl.journal_line"].rows:
        if acct[a][4] == "personnel":
            gl_pers[(p, bu)] = gl_pers.get((p, bu), D0) + amt
    hr_pers: dict[tuple[str, str], Decimal] = {}
    for x in hc:
        k = (x["period_key"], x["bu_id"])
        hr_pers[k] = hr_pers.get(k, D0) + x["payroll_cost"] + x["benefits_cost"] + x["bonus_accrual"]
    res["personnel_gl_vs_hr_breaks"] = sum(1 for k in set(gl_pers) | set(hr_pers) if gl_pers.get(k, D0) != hr_pers.get(k, D0))
    po = {r[0]: r for r in t["erp_proc.purchase_order"].rows}
    inv = t["erp_ap.invoice"].rows
    posted = [i for i in inv if i[8] == "POSTED"]
    ref_count: dict[tuple, int] = {}
    for i in posted:
        ref_count[(i[1], i[3], i[5])] = ref_count.get((i[1], i[3], i[5]), 0) + 1
    inv_by_po: dict[str, Decimal] = {}
    for i in posted:
        if i[3]:
            inv_by_po[i[3]] = inv_by_po.get(i[3], D0) + i[5]
    res["edge_cases"] = {
        "duplicate_invoice": sum(1 for v in ref_count.values() if v > 1),
        "partial_receipt": sum(1 for r in po.values() if r[7] == "PART"),
        "gr_reversal": sum(1 for g in t["erp_proc.goods_receipt"].rows if g[5]),
        "reversed_invoice": sum(1 for i in inv if i[8] == "REVERSED"),
        "cancelled_pr": sum(1 for r in t["erp_proc.purchase_requisition"].rows if r[6] == "CNL"),
        "invoice_without_po": sum(1 for i in inv if i[3] is None),
        "over_invoiced_po": sum(1 for k, v in inv_by_po.items() if v > po[k][6]),
    }
    proc: Procurement = c.facts["proc"]
    approved = next(b for b in c.plan["budgets"] if b["plan_id"] == "FY2026-approved")["lines"]
    av = {code: availability(proc, approved, c.facts["ledger"], code) for code in proc.code_meta}
    res["budget_codes_overspent"] = sorted(k for k, v in av.items() if v[3] < 0)
    res["budget_codes_near_exhausted"] = sorted(k for k, v in av.items() if v[0] > 0 and 0 <= v[3] <= v[0] * Decimal("0.10"))
    filled = {}
    for x in t["hr_core.position"].dicts():
        if x["pos_status"] == "FILLED":
            k = (x["bu_id"], x["department"])
            filled[k] = filled.get(k, D0) + x["fte"]
    res["position_vs_headcount_mismatch"] = sorted(f"{k[0]}/{k[1]}: positions {v} vs headcount {by[(CUTOFF, *k)]['fte_closing']}"
                                                   for k, v in filled.items() if v != by[(CUTOFF, *k)]["fte_closing"])
    base, down = project(c.plan, c.opening, "Base"), project(c.plan, c.opening, "Downside")
    floor = c.plan["policies"]["cash_floor"]
    res["projection"] = {"floor": floor, "base_min_cash": round(base["min_cash"]), "base_breach": base["breach"],
                         "base_max_facility": round(max(base["facility"].values())),
                         "downside_min_cash": round(down["min_cash"]), "downside_first_breach": (down["breach"] or [None])[0],
                         "base_ebitda_12m": round(base["ebitda"])}
    return res


def row_hashes(c: Company) -> dict[str, str]:
    return {name: hashlib.sha256(repr(tb.rows).encode()).hexdigest() for name, tb in c.tables.items()}


def plan_json(c: Company) -> str:
    return json.dumps(c.plan, indent=1, ensure_ascii=False) + "\n"


def build_all() -> list[Company]:
    return [build_cedarline(), build_qarnet()]


# ------------------------------------------------------------------------------------------------------- SQL checks
ASSETS = "('cash', 'ar', 'inventory', 'ppe', 'other_assets')"
SQL_CHECKS: list[tuple[str, str, str]] = [  # (name, what passes, SQL returning a `failures` column; 0 = pass)
    ("bs_balanced", "debits = credits for every entity and month", """
SELECT count(*) AS entity_months, count(*) FILTER (WHERE s <> 0) AS failures
  FROM (SELECT period_key, le_id, sum(closing_dc) AS s FROM erp_gl.balance_snapshot GROUP BY 1, 2) x"""),
    ("bs_assets_eq_liabilities_equity", "assets = liabilities + equity (contract lines) for every entity and month", f"""
SELECT count(*) AS entity_months, count(*) FILTER (WHERE assets <> liab_eq) AS failures
  FROM (SELECT b.period_key, b.le_id,
               sum(b.closing_dc) FILTER (WHERE a.fpa_line IN {ASSETS}) AS assets,
               sum(-b.closing_dc) FILTER (WHERE a.fpa_line NOT IN {ASSETS}) AS liab_eq
          FROM erp_gl.balance_snapshot b JOIN erp_master.gl_account a USING (acct_id) GROUP BY 1, 2) x"""),
    ("equity_moves_by_profit_and_dividends", "group equity changes by net profit less dividends only", """
WITH eq AS (SELECT b.period_key AS p, sum(-b.closing_dc) AS eq FROM erp_gl.balance_snapshot b
              JOIN erp_master.gl_account a USING (acct_id) WHERE a.fpa_line = 'equity' GROUP BY 1),
     np AS (SELECT period_key AS p, sum(-amount_dc) AS np FROM erp_gl.journal_line GROUP BY 1),
     mv AS (SELECT p, eq - lag(eq) OVER (ORDER BY p) - np AS r FROM eq JOIN np USING (p))
SELECT count(*) FILTER (WHERE r < 0) AS dividend_months, -sum(r) FILTER (WHERE r < 0) AS dividends_paid,
       count(*) FILTER (WHERE r > 0) AS failures FROM mv"""),
    ("cash_explained_by_cfo_cfi_cff", "group cash change = operating + investing + financing flows; cash pool nets out", """
WITH bs AS (SELECT b.period_key AS p, a.fpa_line AS line,
                   sum(CASE a.normal_side WHEN 'D' THEN b.closing_dc ELSE -b.closing_dc END) AS bal
              FROM erp_gl.balance_snapshot b JOIN erp_master.gl_account a USING (acct_id) GROUP BY 1, 2),
     d AS (SELECT p, line, bal - lag(bal) OVER (PARTITION BY line ORDER BY p) AS chg FROM bs),
     w AS (SELECT p, sum(chg) FILTER (WHERE line = 'cash') AS cash, sum(chg) FILTER (WHERE line = 'ar') AS ar,
                  sum(chg) FILTER (WHERE line = 'inventory') AS inv, sum(chg) FILTER (WHERE line = 'ppe') AS ppe,
                  sum(chg) FILTER (WHERE line = 'other_assets') AS oth_a, sum(chg) FILTER (WHERE line = 'ap') AS ap,
                  sum(chg) FILTER (WHERE line = 'accrued_payroll') AS acc, sum(chg) FILTER (WHERE line = 'debt') AS debt,
                  sum(chg) FILTER (WHERE line = 'facility') AS fac, sum(chg) FILTER (WHERE line = 'other_liabilities') AS oth_l,
                  sum(chg) FILTER (WHERE line = 'equity') AS eq
             FROM d GROUP BY 1),
     pl AS (SELECT j.period_key AS p, sum(-j.amount_dc) AS np,
                   sum(j.amount_dc) FILTER (WHERE a.fpa_line = 'depreciation') AS da
              FROM erp_gl.journal_line j JOIN erp_master.gl_account a USING (acct_id) GROUP BY 1),
     cf AS (SELECT w.p, w.cash, pl.np + pl.da - w.ar - w.inv + w.ap + w.acc AS cfo, -(w.ppe + pl.da) AS cfi,
                   w.debt + w.fac + (w.eq - pl.np) AS cff, w.oth_l - w.oth_a AS pool
              FROM w JOIN pl USING (p) WHERE w.cash IS NOT NULL)
SELECT count(*) AS months, round(sum(cfo)) AS cfo, round(sum(cfi)) AS cfi, round(sum(cff)) AS cff, round(sum(cash)) AS cash_change,
       count(*) FILTER (WHERE cash <> cfo + cfi + cff + pool OR pool <> 0) AS failures FROM cf"""),
    ("working_capital_days", "AR, inventory and AP equal revenue x DSO, cost of sales x DIO, purchases x DPO over the "
     "month's days (driver_actual)", """
WITH pl AS (SELECT j.period_key AS p, j.le_id AS e, sum(-j.amount_dc) FILTER (WHERE a.fpa_line = 'revenue') AS rev,
                   sum(j.amount_dc) FILTER (WHERE a.fpa_line = 'cogs') AS cogs
              FROM erp_gl.journal_line j JOIN erp_master.gl_account a USING (acct_id) GROUP BY 1, 2),
     bs AS (SELECT b.period_key AS p, b.le_id AS e, sum(b.closing_dc) FILTER (WHERE a.fpa_line = 'ar') AS ar,
                   sum(b.closing_dc) FILTER (WHERE a.fpa_line = 'inventory') AS inv,
                   sum(-b.closing_dc) FILTER (WHERE a.fpa_line = 'ap') AS ap
              FROM erp_gl.balance_snapshot b JOIN erp_master.gl_account a USING (acct_id) GROUP BY 1, 2),
     dr AS (SELECT period_key AS p, le_id AS e, max(value) FILTER (WHERE driver_code = 'dso_days') AS dso,
                   max(value) FILTER (WHERE driver_code = 'dio_days') AS dio, max(value) FILTER (WHERE driver_code = 'dpo_days') AS dpo
              FROM ops.driver_actual GROUP BY 1, 2),
     x AS (SELECT bs.*, coalesce(pl.rev, 0) AS rev, coalesce(pl.cogs, 0) AS cogs, dr.dso, dr.dio, dr.dpo,
                  lag(bs.inv) OVER (PARTITION BY bs.e ORDER BY bs.p) AS inv_prev,
                  extract(day FROM to_date(bs.p, 'YYYY-MM') + interval '1 month - 1 day') AS dd
             FROM bs JOIN dr USING (p, e) LEFT JOIN pl USING (p, e))
SELECT count(*) AS entity_months,
       count(*) FILTER (WHERE abs(ar - round(rev * dso / dd, 2)) > 0.01 OR abs(inv - round(cogs * dio / dd, 2)) > 0.01
                          OR (inv_prev IS NOT NULL AND abs(ap - round((inv - inv_prev + cogs) * dpo / dd, 2)) > 0.01)) AS failures
  FROM x"""),
    ("revenue_eq_volume_x_price", "revenue = volume x price to the cent for every entity and month", """
WITH pl AS (SELECT j.period_key AS p, j.le_id AS e, sum(-j.amount_dc) AS rev FROM erp_gl.journal_line j
              JOIN erp_master.gl_account a USING (acct_id) WHERE a.fpa_line = 'revenue' GROUP BY 1, 2),
     dr AS (SELECT period_key AS p, le_id AS e, max(value) FILTER (WHERE driver_code = 'volume') AS vol,
                   max(value) FILTER (WHERE driver_code = 'price') AS price FROM ops.driver_actual GROUP BY 1, 2)
SELECT count(*) AS entity_months, count(*) FILTER (WHERE round(vol * price, 2) IS DISTINCT FROM rev) AS failures
  FROM pl LEFT JOIN dr USING (p, e)"""),
    ("headcount_rollforward", "opening + hires - exits + transfers in - out = closing; next opening = closing; group "
     "transfers in = out", """
WITH h AS (SELECT *, lag(fte_closing) OVER (PARTITION BY le_id, bu_id, department ORDER BY period_key) AS prev_close
             FROM hr_core.headcount_monthly),
     t AS (SELECT period_key, sum(transfers_in) - sum(transfers_out) AS net FROM hr_core.headcount_monthly GROUP BY 1)
SELECT (SELECT count(*) FROM h) AS dept_months,
       (SELECT count(*) FROM h WHERE fte_opening + hires - exits + transfers_in - transfers_out <> fte_closing)
     + (SELECT count(*) FROM h WHERE prev_close IS NOT NULL AND prev_close <> fte_opening)
     + (SELECT count(*) FROM t WHERE net <> 0) AS failures"""),
    ("personnel_gl_eq_hr", "personnel in the ledger = payroll + benefits + bonus accrual in HR, per unit and month", """
WITH gl AS (SELECT j.period_key AS p, j.bu_id, sum(j.amount_dc) AS cost FROM erp_gl.journal_line j
              JOIN erp_master.gl_account a USING (acct_id) WHERE a.fpa_line = 'personnel' GROUP BY 1, 2),
     hr AS (SELECT period_key AS p, bu_id, sum(payroll_cost + benefits_cost + bonus_accrual) AS cost
              FROM hr_core.headcount_monthly GROUP BY 1, 2)
SELECT count(*) AS unit_months, count(*) FILTER (WHERE gl.cost IS DISTINCT FROM hr.cost) AS failures
  FROM gl FULL JOIN hr USING (p, bu_id)"""),
    ("intercompany_nets_to_zero", "cash-pool receivables = payables every month (the elimination rule)", """
SELECT count(*) AS months, count(*) FILTER (WHERE s <> 0) AS failures
  FROM (SELECT b.period_key, sum(b.closing_dc) AS s FROM erp_gl.balance_snapshot b JOIN erp_master.gl_account a USING (acct_id)
         WHERE a.acct_name LIKE 'Intercompany%' GROUP BY 1) x"""),
    ("commitment_edge_cases", "each M6 edge case is present at least once", """
SELECT *, (duplicate_invoice = 0)::int + (partial_receipt = 0)::int + (gr_reversal = 0)::int + (reversed_invoice = 0)::int
        + (cancelled_pr = 0)::int + (invoice_without_po = 0)::int + (over_invoiced_po = 0)::int AS failures
  FROM (SELECT (SELECT count(*) FROM (SELECT 1 FROM erp_ap.invoice WHERE inv_status = 'POSTED' AND po_no IS NOT NULL
                                       GROUP BY vendor_ref, po_no, po_item, inv_value HAVING count(*) > 1) d) AS duplicate_invoice,
               (SELECT count(*) FROM erp_proc.purchase_order WHERE po_status = 'PART') AS partial_receipt,
               (SELECT count(*) FROM erp_proc.goods_receipt WHERE reversed_gr_doc IS NOT NULL) AS gr_reversal,
               (SELECT count(*) FROM erp_ap.invoice WHERE inv_status = 'REVERSED') AS reversed_invoice,
               (SELECT count(*) FROM erp_proc.purchase_requisition WHERE pr_status = 'CNL') AS cancelled_pr,
               (SELECT count(*) FROM erp_ap.invoice WHERE po_no IS NULL) AS invoice_without_po,
               (SELECT count(*) FROM (SELECT 1 FROM erp_proc.purchase_order o JOIN erp_ap.invoice i USING (po_no, po_item)
                                       WHERE i.inv_status = 'POSTED' GROUP BY o.po_no, o.po_item, o.net_value
                                      HAVING sum(i.inv_value) > o.net_value) x) AS over_invoiced_po) c"""),
    ("invoices_within_ledger", "posted order invoices never exceed the ledger cost of their cost centre, account and month", """
WITH inv AS (SELECT to_char(i.inv_date, 'YYYY-MM') AS p, c.cc_id, c.acct_id, sum(i.inv_value) AS inv
               FROM erp_ap.invoice i JOIN erp_proc.purchase_order o USING (po_no, po_item)
               JOIN erp_master.budget_code c ON c.budget_code = o.budget_code
              WHERE i.inv_status = 'POSTED' GROUP BY 1, 2, 3),
     gl AS (SELECT period_key AS p, cc_id, acct_id, sum(amount_dc) AS cost FROM erp_gl.journal_line GROUP BY 1, 2, 3)
SELECT count(*) AS cells, count(*) FILTER (WHERE gl.cost IS NULL OR inv.inv > gl.cost) AS failures
  FROM inv LEFT JOIN gl USING (p, cc_id, acct_id)"""),
    ("periods_and_cutoff", "22 closed periods to 2026-10, 2026-11 open, no actual rows after the cutoff", """
SELECT count(*) FILTER (WHERE period_status = 'C') AS closed, max(period_key) FILTER (WHERE period_status = 'C') AS last_closed,
       count(*) FILTER (WHERE period_status = 'O') AS open_periods,
       (count(*) FILTER (WHERE period_status = 'C') <> 22)::int + (count(*) FILTER (WHERE period_status = 'O') <> 1)::int
     + ((SELECT count(*) FROM erp_gl.journal_line WHERE period_key > '2026-10')
      + (SELECT count(*) FROM erp_gl.balance_snapshot WHERE period_key > '2026-10')
      + (SELECT count(*) FROM hr_core.headcount_monthly WHERE period_key > '2026-10')
      + (SELECT count(*) FROM ops.driver_actual WHERE period_key > '2026-10') > 0)::int AS failures
  FROM erp_master.fiscal_period"""),
    ("positions_vs_headcount", "exactly one deliberate inconsistency: filled positions differ from headcount in one "
     "department", """
WITH pos AS (SELECT bu_id, department, sum(fte) AS filled FROM hr_core.position WHERE pos_status = 'FILLED' GROUP BY 1, 2),
     hc AS (SELECT bu_id, department, fte_closing FROM hr_core.headcount_monthly WHERE period_key = '2026-10')
SELECT string_agg(bu_id || '/' || department || ': positions ' || filled || ' vs headcount ' || fte_closing, '; ') AS mismatch,
       abs(count(*) - 1) AS failures
  FROM pos JOIN hc USING (bu_id, department) WHERE filled <> fte_closing"""),
    ("commitments_by_budget_code", "information: 2026 actual, open orders and approved requisitions per budget code "
     "(availability = FY2026 budget from the plan fixture - these)", """
WITH a AS (SELECT c.budget_code, sum(j.amount_dc) AS actual_2026 FROM erp_master.budget_code c
             JOIN erp_gl.journal_line j ON j.cc_id = c.cc_id AND j.acct_id = c.acct_id AND j.period_key BETWEEN '2026-01' AND '2026-10'
            GROUP BY 1),
     i AS (SELECT po_no, po_item, sum(inv_value) AS inv FROM erp_ap.invoice WHERE inv_status = 'POSTED' GROUP BY 1, 2),
     o AS (SELECT o.budget_code, sum(greatest(0, o.net_value - coalesce(i.inv, 0))) AS open_orders
             FROM erp_proc.purchase_order o LEFT JOIN i USING (po_no, po_item) WHERE o.po_status <> 'CANC' GROUP BY 1),
     r AS (SELECT budget_code, sum(value_lc) AS approved_prs FROM erp_proc.purchase_requisition WHERE pr_status = 'APP' GROUP BY 1)
SELECT string_agg(budget_code || ' ' || actual_2026 || ' / ' || coalesce(open_orders, 0) || ' / ' || coalesce(approved_prs, 0),
                  '; ' ORDER BY budget_code) AS actual_open_reserved, 0 AS failures
  FROM a LEFT JOIN o USING (budget_code) LEFT JOIN r USING (budget_code)"""),
]


def run_checks() -> bool:
    import psycopg  # noqa: PLC0415

    user = os.environ.get("POSTGRES_USER", "postgres")
    pw = os.environ["POSTGRES_PASSWORD"]
    host = os.environ.get("DEMO_PG_HOST", "localhost")
    port = os.environ.get("DEMO_PG_PORT", os.environ.get("POSTGRES_PORT", "5432"))
    ok = True
    for db in DATABASES:
        print(f"== {db}")
        with psycopg.connect(f"postgresql://{user}:{pw}@{host}:{port}/{db}") as conn:
            for name, _what, stmt in SQL_CHECKS:
                cur = conn.execute(stmt)
                row = dict(zip([d.name for d in cur.description], cur.fetchone()))
                fails = row.pop("failures")
                ok = ok and fails == 0
                print(f"  {'PASS' if fails == 0 else 'FAIL'} {name}: " + ", ".join(f"{k}={v}" for k, v in row.items()))
    return ok


# -------------------------------------------------------------------------------------------------------------- load
def load(companies: list[Company], reset: bool) -> None:
    import psycopg  # noqa: PLC0415 - only the loader needs a database
    from psycopg import sql  # noqa: PLC0415

    user = os.environ.get("POSTGRES_USER", "postgres")
    pw = os.environ["POSTGRES_PASSWORD"]
    host = os.environ.get("DEMO_PG_HOST", "localhost")
    port = os.environ.get("DEMO_PG_PORT", os.environ.get("POSTGRES_PORT", "5432"))
    base = f"postgresql://{user}:{pw}@{host}:{port}"
    for c in companies:
        db = c.tenant_id
        assert db in DATABASES, db  # never touch another database
        with psycopg.connect(base + "/postgres", autocommit=True) as conn:
            exists = conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (db,)).fetchone()
            if exists and reset:
                conn.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname=%s AND pid<>pg_backend_pid()", (db,))
                conn.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(db)))
                exists = None
            if not exists:
                conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db)))
            conn.execute(sql.SQL("COMMENT ON DATABASE {} IS {}").format(
                sql.Identifier(db), sql.Literal(f"{c.plan['company_name']} warehouse for the Budgeting & FP&A demo. {LABEL}. "
                                                f"{FIXTURE_VERSION}, seed {SEED}.")))
        with psycopg.connect(f"{base}/{db}") as conn:
            for name, tb in c.tables.items():
                schema, table = name.split(".")
                conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema)))
                conn.execute(sql.SQL("DROP TABLE IF EXISTS {}.{} CASCADE").format(sql.Identifier(schema), sql.Identifier(table)))
                cols = sql.SQL(", ").join(sql.SQL("{} {}").format(sql.Identifier(cn), sql.SQL(ct)) for cn, ct in tb.columns)
                pk = sql.SQL(", ").join(sql.Identifier(k) for k in tb.pk)
                conn.execute(sql.SQL("CREATE TABLE {}.{} ({}, PRIMARY KEY ({}))").format(
                    sql.Identifier(schema), sql.Identifier(table), cols, pk))
                conn.execute(sql.SQL("COMMENT ON TABLE {}.{} IS {}").format(sql.Identifier(schema), sql.Identifier(table),
                                                                            sql.Literal(tb.comment)))
                with conn.cursor().copy(sql.SQL("COPY {}.{} FROM STDIN").format(sql.Identifier(schema), sql.Identifier(table))) as cp:
                    for row in tb.rows:
                        cp.write_row(row)
            for src, cols, dst, ref in FKS:
                s1, t1 = src.split(".")
                s2, t2 = dst.split(".")
                conn.execute(sql.SQL("ALTER TABLE {}.{} ADD FOREIGN KEY ({}) REFERENCES {}.{} ({})").format(
                    sql.Identifier(s1), sql.Identifier(t1), sql.SQL(", ").join(map(sql.Identifier, cols)),
                    sql.Identifier(s2), sql.Identifier(t2), sql.SQL(", ").join(map(sql.Identifier, ref))))
            conn.commit()
        print(f"{db}: loaded {sum(len(tb.rows) for tb in c.tables.values()):,d} rows in {len(c.tables)} tables")
        for name, tb in c.tables.items():
            print(f"  {name:36s} {len(tb.rows):>7,d}")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--load", action="store_true", help="create and load the two warehouse databases")
    ap.add_argument("--reset", action="store_true", help="drop and recreate the two databases first")
    ap.add_argument("--json-dir", help="where to write plan_<tenant>.json (default: next to this file)")
    ap.add_argument("--no-json", action="store_true", help="do not write the plan fixtures")
    ap.add_argument("--summary", action="store_true", help="print row counts, checks and the reference projection")
    ap.add_argument("--check", action="store_true", help="run the SQL checks against the loaded databases")
    a = ap.parse_args(argv)
    companies = build_all()
    here = globals().get("__file__")
    db_mode = a.load or a.check
    out_dir = Path(a.json_dir) if a.json_dir else (Path(here).resolve().parent if here and not db_mode else None)
    if out_dir and not a.no_json:
        for c in companies:
            (out_dir / f"plan_{c.tenant_id}.json").write_text(plan_json(c), encoding="utf-8")
            print(f"wrote {out_dir / f'plan_{c.tenant_id}.json'}")
    if a.summary:
        for c in companies:
            print(f"== {c.tenant_id}")
            for name, tb in c.tables.items():
                print(f"  {name:36s} {len(tb.rows):>7,d}")
            print(json.dumps(checks(c), indent=1, default=str))
    if a.load:
        load(companies, a.reset)
    if a.check and not run_checks():
        raise SystemExit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
