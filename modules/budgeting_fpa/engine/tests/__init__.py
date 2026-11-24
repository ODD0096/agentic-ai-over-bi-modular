"""Tests for the FP&A engine. ``make_input`` builds the small synthetic two-entity model the engine tests share.

The figures are synthetic test values (not a company's data): two entities, cutoff 2026-10, twelve forward months
2026-11..2027-10, opening balance sheets that balance, three closed months of actuals.
"""

from __future__ import annotations

from typing import Any

from modules.budgeting_fpa.engine.statements import (
    EntityBaseline,
    ModelInput,
    Policies,
    forward_periods,
)

CUTOFF = "2026-10"
PERIODS = forward_periods(CUTOFF, 12)


def _flat(value: float) -> dict[str, float]:
    return {p: value for p in PERIODS}


def _workforce(opening: float, cost: float, hires: dict[str, float] | None = None,
               exits: dict[str, float] | None = None) -> dict[str, dict[str, float]]:
    rows: dict[str, dict[str, float]] = {}
    for i, p in enumerate(PERIODS):
        row = {"hires": (hires or {}).get(p, 0.0), "exits": (exits or {}).get(p, 0.0), "transfers_in": 0.0,
               "transfers_out": 0.0, "cost_per_fte_month": cost, "benefits_pct": 20.0, "bonus_pct": 10.0}
        if i == 0:
            row["opening_fte"] = opening
        rows[p] = row
    return rows


def make_input(*, cash_floor: float = 100_000.0, facility_limit: float = 1_000_000.0, e1_cash: float = 500_000.0,
               e2_other_opex: float = 120_000.0, **policy: Any) -> ModelInput:
    """Two entities: E1 (parent; volume x price, term debt, capex) and E2 (revenue driver)."""
    e1_opening = {"cash": e1_cash, "ar": 1_700_000.0, "inventory": 700_000.0, "ppe": 5_000_000.0,
                  "other_assets": 300_000.0, "ap": 600_000.0, "accrued_payroll": 50_000.0, "debt": 2_000_000.0,
                  "facility": 0.0, "other_liabilities": 150_000.0}
    e1_opening["equity"] = (sum(e1_opening[k] for k in ("cash", "ar", "inventory", "ppe", "other_assets"))
                            - sum(e1_opening[k] for k in ("ap", "accrued_payroll", "debt", "facility",
                                                          "other_liabilities")))
    e2_opening = {"cash": 300_000.0, "ar": 1_500_000.0, "inventory": 250_000.0, "ppe": 1_200_000.0,
                  "other_assets": 100_000.0, "ap": 400_000.0, "accrued_payroll": 20_000.0, "debt": 0.0,
                  "facility": 0.0, "other_liabilities": 80_000.0}
    e2_opening["equity"] = (300_000.0 + 1_500_000.0 + 250_000.0 + 1_200_000.0 + 100_000.0
                            - 400_000.0 - 20_000.0 - 80_000.0)
    actual = {"revenue": 1_150_000.0, "cogs": -690_000.0, "personnel": -290_000.0, "other_opex": -140_000.0}
    e1 = EntityBaseline(
        entity_id="E1",
        opening=e1_opening,
        actuals={p: dict(actual) for p in ("2026-08", "2026-09", "2026-10")},
        drivers={
            "volume": _flat(10_000.0), "price": _flat(140.0), "cogs_pct": _flat(60.0), "other_opex": _flat(150_000.0),
            "inflation_pct": {p: 3.0 for p in PERIODS if p >= "2027-01"},
            "dso_days": _flat(45.0), "dio_days": _flat(30.0), "dpo_days": _flat(40.0),
            "scheduled_repayment": _flat(20_000.0),
        },
    )
    e2 = EntityBaseline(
        entity_id="E2",
        opening=e2_opening,
        actuals={p: {"revenue": 790_000.0, "cogs": -430_000.0, "personnel": -170_000.0, "other_opex": -115_000.0}
                 for p in ("2026-08", "2026-09", "2026-10")},
        drivers={
            "revenue": _flat(800_000.0), "cogs_pct": _flat(55.0), "other_opex": _flat(e2_other_opex),
            "dso_days": _flat(60.0), "dio_days": _flat(20.0), "dpo_days": _flat(30.0),
        },
    )
    policies = {"cash_floor": cash_floor, "facility_limit": facility_limit, "facility_rate_pct": 6.0,
                "debt_rate_pct": 5.0, "tax_rate": 0.25, "depreciation_rate_annual": 0.10, "bonus_payment_month": 3}
    policies.update(policy)
    return ModelInput(
        cutoff=CUTOFF,
        periods=list(PERIODS),
        entities=[e1, e2],
        policies=Policies(**policies),
        workforce={"E1": _workforce(40.0, 6_000.0, hires={"2027-01": 2.0, "2027-04": 1.0}, exits={"2027-02": 1.0}),
                   "E2": _workforce(25.0, 5_500.0, hires={"2027-03": 1.0})},
        capex={"E1": {"2027-01": 300_000.0, "2027-06": 150_000.0}, "E2": {"2027-03": 100_000.0}},
    )
