"""The recurring cost model: per entity, cost lines with account, cost centre, transaction currency,
2026 monthly level, routing (purchase order or direct invoice) and supplier category.

Plan (budget) amount for year Y = base x 1.03^(Y-2026) x (1 + 1% budget bias); actual = plan x (1 + 3.5% noise).
"""

from __future__ import annotations

from datetime import date
from typing import Any

from ..util import cents, rnorm

# (key, account, cc_fn, ccy, monthly 2026 level in txn ccy, route, supplier category)
COST_LINES: dict[str, list[tuple[str, str, str, str, float, str, str]]] = {
    "NEG-001": [("GA_PROF", "530200", "FIN", "AED", 2.0e6, "direct", "PROF"), ("GA_IT", "530100", "EXEC", "AED", 0.9e6, "direct", "IT"),
                ("GA_FAC", "530400", "BOARD", "AED", 1.1e6, "direct", "FACIL")],
    "NEG-002": [("LIFT_CONTR", "510100", "OPS", "AED", 30.0e6, "po", "CONTRACTOR"), ("LIFT_CHEM", "510110", "OPS", "AED", 5.5e6, "po", "CHEMICALS"),
                ("LIFT_POWER", "510120", "OPS", "AED", 7.5e6, "direct", "POWER"), ("MAINT", "510300", "MAINT", "AED", 9.0e6, "po", "MAINT"),
                ("INTERV", "510200", "WELLS", "AED", 3.5e6, "po", "WELLSVC"), ("GA_IT", "530100", "ADMIN", "AED", 0.8e6, "direct", "IT"),
                ("GA_PROF", "530200", "ADMIN", "AED", 1.2e6, "direct", "PROF"), ("GA_INS", "530300", "HSE", "AED", 1.5e6, "direct", "INSUR"),
                ("GA_FAC", "530400", "ADMIN", "AED", 0.7e6, "direct", "FACIL")],
    "NEG-003": [("LIFT_CONTR", "510100", "OPS", "AED", 20.0e6, "po", "CONTRACTOR"), ("LIFT_VESSEL", "510100", "MARINE", "EUR", 8.0e6, "po", "VESSEL"),
                ("SUBSEA", "510300", "MAINT", "GBP", 7.0e6, "po", "SUBSEA"), ("LIFT_CHEM", "510110", "OPS", "AED", 4.0e6, "po", "CHEMICALS"),
                ("LIFT_POWER", "510120", "OPS", "AED", 6.0e6, "direct", "POWER"), ("MAINT", "510300", "MAINT", "AED", 8.0e6, "po", "MAINT"),
                ("INTERV", "510200", "WELLS", "AED", 3.0e6, "po", "WELLSVC"), ("GA_IT", "530100", "ADMIN", "AED", 0.6e6, "direct", "IT"),
                ("GA_INS", "530300", "HSE", "AED", 2.2e6, "direct", "INSUR"), ("GA_FAC", "530400", "ADMIN", "AED", 0.5e6, "direct", "FACIL")],
    "NEG-004": [("PROC_OPEX", "510800", "PLANT", "AED", 14.0e6, "po", "MAINT"), ("PIPE_OPEX", "510800", "PIPE", "AED", 3.0e6, "po", "CONTRACTOR"),
                ("GA_PROF", "530200", "ADMIN", "AED", 1.0e6, "direct", "PROF")],
    "NEG-005": [("GA_IT", "530100", "TRADE", "USD", 0.45e6, "direct", "IT"), ("GA_PROF", "530200", "ADMIN", "USD", 0.35e6, "direct", "PROF")],
    "NEG-006": [("GA_IT", "530100", "IT", "AED", 6.0e6, "po", "IT"), ("GA_PROF", "530200", "LEGAL", "AED", 3.0e6, "direct", "PROF"),
                ("GA_FAC", "530400", "HR", "AED", 2.0e6, "direct", "FACIL"), ("GA_INS", "530300", "FIN", "AED", 1.2e6, "direct", "INSUR")],
    "NEG-007": [("EXPL", "540100", "EXPL", "OMR", 0.9e6, "po", "SEISMIC"), ("GA_FAC", "530400", "ADMIN", "OMR", 0.05e6, "direct", "FACIL")],
    "NEG-008": [("LIFT_CONTR", "510100", "OPS", "OMR", 3.2e6, "po", "CONTRACTOR"), ("LIFT_CHEM", "510110", "OPS", "OMR", 0.55e6, "po", "CHEMICALS"),
                ("LIFT_POWER", "510120", "OPS", "OMR", 0.7e6, "direct", "POWER"), ("MAINT", "510300", "MAINT", "OMR", 1.1e6, "po", "MAINT"),
                ("INTERV", "510200", "WELLS", "OMR", 0.3e6, "po", "WELLSVC"), ("GA_PROF", "530200", "ADMIN", "OMR", 0.12e6, "direct", "PROF"),
                ("GA_INS", "530300", "HSE", "OMR", 0.13e6, "direct", "INSUR")],
    "NEG-009": [("PIPE_OPEX", "510800", "PIPE", "OMR", 0.9e6, "po", "MAINT"), ("GA_FAC", "530400", "ADMIN", "OMR", 0.04e6, "direct", "FACIL")],
    "NEG-010": [("GA_PROF", "530200", "JVMGT", "USD", 0.3e6, "direct", "PROF")],
    "NEG-011": [("GAS_OPEX", "510800", "GASOPS", "QAR", 6.0e6, "po", "MAINT"), ("GA_FAC", "530400", "ADMIN", "QAR", 0.4e6, "direct", "FACIL")],
    "NEG-012": [("GA_PROF", "530200", "TREAS", "USD", 0.15e6, "direct", "PROF")],
    "NEG-013": [("SVC_COST", "510900", "SERV", "GBP", 2.5e6, "po", "CONTRACTOR"), ("GA_FAC", "530400", "ADMIN", "GBP", 0.3e6, "direct", "FACIL")],
    "NEG-014": [("SVC_COST", "510900", "PROJ", "GBP", 1.8e6, "po", "EPC"), ("GA_FAC", "530400", "ADMIN", "GBP", 0.2e6, "direct", "FACIL")],
    "NEG-015": [("REF_OPEX", "510700", "REFOPS", "EUR", 22.0e6, "po", "REFCHEM"), ("REF_MAINT", "510300", "REFMAINT", "EUR", 6.0e6, "po", "MAINT"),
                ("REF_POWER", "510700", "REFOPS", "EUR", 9.0e6, "direct", "POWER"), ("GA_PROF", "530200", "ADMIN", "EUR", 1.0e6, "direct", "PROF")],
    "NEG-016": [("LOGIST", "510500", "LOGIST", "EUR", 3.0e6, "po", "LOGIST"), ("GA_PROF", "530200", "ADMIN", "EUR", 0.8e6, "direct", "PROF")],
}

# Intercompany recurring charges: (seller, buyer, revenue acct, cost acct, ccy, monthly amount, cc_fn seller, cc_fn buyer)
IC_FEES = [("NEG-006", b, "400700", "530500", "AED", amt, "FIN", fn) for b, amt, fn in [
    ("NEG-002", 3.0e6, "ADMIN"), ("NEG-003", 2.5e6, "ADMIN"), ("NEG-004", 1.2e6, "ADMIN"), ("NEG-005", 0.3e6, "ADMIN"),
    ("NEG-007", 0.4e6, "ADMIN"), ("NEG-008", 2.0e6, "ADMIN"), ("NEG-009", 0.4e6, "ADMIN"), ("NEG-010", 0.3e6, "ADMIN"),
    ("NEG-011", 0.4e6, "ADMIN"), ("NEG-013", 0.5e6, "ADMIN"), ("NEG-014", 0.3e6, "ADMIN"), ("NEG-015", 2.0e6, "ADMIN"),
    ("NEG-016", 0.5e6, "ADMIN"), ("NEG-012", 0.1e6, "TREAS")]]
IC_FEES.append(("NEG-013", "NEG-003", "400510", "510100", "GBP", 2.5e6, "SERV", "OPS"))
THIRD_PARTY_SERVICES = [("NEG-013", "NEG-CUS-SVC01", "GBP", 1.5e6, "SERV"), ("NEG-014", "NEG-CUS-SVC02", "GBP", 2.0e6, "PROJ"),
                        ("NEG-014", "NEG-CUS-SVC03", "GBP", 1.0e6, "PROJ")]
TERMINAL_FEE_USD_BBL = {"FLD-UAE-A": 0.35, "FLD-UAE-B": 0.40}
MARKETING_FEE_USD_BBL = 0.12
DDA_USD_BOE = 8.5
DDA_FIXED_USD = {"NEG-004": 6.0e6, "NEG-009": 2.2e6, "NEG-011": 1.1e6, "NEG-015": 9.0e6, "NEG-016": 0.6e6,
                 "NEG-006": 0.9e6, "NEG-001": 0.2e6, "NEG-013": 0.4e6, "NEG-014": 0.2e6, "NEG-005": 0.05e6}
DEBT_USD = 2.4e9
INTEREST_RATE = 0.055


def plan_c(base: float, year: int, *keys: Any) -> int:
    return cents(base * 1.03 ** (year - 2026) * (1 + 0.01 * rnorm("budbias", year, *keys)))


def actual_c(base: float, mo: date, *keys: Any) -> int:
    return cents(base * 1.03 ** (mo.year - 2026) * (1 + 0.035 * rnorm("act", mo, *keys)))
