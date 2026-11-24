"""The Target Processing switches (Step 06 §14 M1/M6: built behind a feature flag, with a rollback switch).

``FF_TARGETS_V1`` (default on): ``0`` turns the façade off — ``/api/targets/v1`` answers a typed 503 ``NOT_ENABLED``,
the PLAN-01/PLAN-04 widgets read NOT_READY and the target gate checks fail closed. Nothing is deleted: packages,
revisions, calculation runs, decisions and their ledger events stay.

``FF_TARGETS_REQUIRE_FINANCIAL_VALIDATION`` (default off; spec §3.1 "quick target planning", §9.1 TP-H10): when on,
G1 needs a financially verified package (a complete FY simulation run attached); when off, a package that is not
financially validated may go to G1 with that stated as a condition. Qarnet's FY2027 simulation covers 10 of 12 months,
so with the flag on its packages are blocked — honestly.
"""

from __future__ import annotations

import os

FLAG = "FF_TARGETS_V1"
FEASIBILITY_FLAG = "FF_TARGETS_REQUIRE_FINANCIAL_VALIDATION"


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


def require_financial_validation() -> bool:
    return _on(FEASIBILITY_FLAG, "0")


def policy() -> dict[str, object]:
    """The target-setting policy in force (part of every revision's hash: a policy change makes drafts stale)."""
    return {
        "id": "ff.targets.policy.v1",
        "require_financial_validation": require_financial_validation(),
        "allocation_required": ["REV_FY", "EBITDA_FY", "CAPEX_FY"],
        "mandatory_metrics": ["REV_FY", "EBITDA_FY", "CASH_YE", "CAPEX_FY"],
        "materiality_growth_pct": 25,
        "ytd_only_baseline_allowed": True,
    }


def state() -> dict[str, object]:
    on = enabled()
    return {
        "targets_v1": on,
        "flag": FLAG,
        "status": "ENABLED" if on else "ROLLED_BACK",
        "require_financial_validation": require_financial_validation(),
        "kept_when_off": [
            "target packages, revisions and calculation runs",
            "G1 decisions",
            "Work ledger events",
        ],
    }
