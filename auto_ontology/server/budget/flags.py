"""The Budget Submission switches (Step 07 §13 PR sequence: built behind a feature flag, with a rollback switch).

``FF_BUDGET_SUBMISSIONS_V1`` (default on): ``0`` turns the façade off — ``/api/budget/v1`` answers a typed 503
``NOT_ENABLED``, the PLAN-05/08/09 and CTRL-04 widgets read NOT_READY and the budget gate checks fail closed. Nothing
is deleted: cycles, submissions, revisions, manifests, runs and their ledger events stay.

``FF_BUDGET_REQUIRE_THREE_STATEMENTS`` (default off; spec §5.6, §8.4 ``budget_g3_finance_input_binding``): when on, G3
needs a budget-bound three-statement run (balance sheet and cash flow from the exact budget candidate). No published
``BudgetDriverMapping`` exists yet, so with the flag on every G3 fails closed — honestly. When off, the G3 run is
``CALCULATED_WITH_LIMITATIONS`` (P&L, reconciliation and tie-outs only) and the controller acknowledges that the
balance sheet and cash flow are not verified. A run is never labelled ``VERIFIED`` without them.

``FF_BUDGET_G3_STRICT_INDEPENDENCE`` (default off; spec BD-084 "where published SoD policy requires independence"):
when on, a financial controller who submitted a business unit's budget in the candidate cannot confirm G3; when off,
that is a disclosed qualification the controller acknowledges (Qarnet: the group controller also owns Corporate).
A reviewer or the G2 decider never confirms G3, whatever the flag.
"""

from __future__ import annotations

import os

FLAG = "FF_BUDGET_SUBMISSIONS_V1"
STATEMENTS_FLAG = "FF_BUDGET_REQUIRE_THREE_STATEMENTS"
STRICT_FLAG = "FF_BUDGET_G3_STRICT_INDEPENDENCE"


def _on(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() not in (
        "0",
        "false",
        "off",
        "no",
        "",
    )


def enabled() -> bool:
    return _on(FLAG, "1")


def require_three_statements() -> bool:
    return _on(STATEMENTS_FLAG, "0")


def strict_independence() -> bool:
    return _on(STRICT_FLAG, "0")


def policy() -> dict[str, object]:
    """The budget-submission policy in force, pinned (hashed) into each cycle: a change applies to new cycles only."""
    return {
        "id": "ff.budget.policy.v1",
        "require_three_statements": require_three_statements(),
        "g3_strict_independence": strict_independence(),
        "budget_lines": ["revenue", "cogs", "personnel", "other_opex", "depreciation"],
        "required_months": 12,
        "materiality_gap_pct": 5,
        "waivable_reason_codes": [
            "LATE_SUBMISSION",
            "NO_SUBMISSION",
            "NO_EVIDENCE",
            "SCOPE_CONFLICT",
            "MISSING_DRIVER",
        ],
        "never_waivable_reason_codes": [
            "INCOMPLETE_MONTHS",
            "MISSING_GL_ACCOUNT",
            "SOURCE_STALE",
            "DATA_QUALITY_BLOCK",
            "FINANCIAL_CONTROL_BREACH",
        ],
        "waiver_max_days": 30,
    }


def state() -> dict[str, object]:
    on = enabled()
    return {
        "budget_submissions_v1": on,
        "flag": FLAG,
        "status": "ENABLED" if on else "ROLLED_BACK",
        "require_three_statements": require_three_statements(),
        "g3_strict_independence": strict_independence(),
        "kept_when_off": [
            "budget cycles, submissions and revisions",
            "G2 manifests and G3 calculation runs",
            "Work ledger events",
        ],
    }
