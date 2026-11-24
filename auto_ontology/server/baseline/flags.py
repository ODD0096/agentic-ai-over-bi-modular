"""The Financial Baseline façade switch (Step 05 §0.1: built behind a feature flag, with a rollback switch).

On by default. ``FF_BASELINE_V1=0`` turns the façade off: ``/api/finance/baselines`` answers a typed 503
``NOT_ENABLED`` and the baseline widget providers return NOT_READY. Nothing is deleted: packages, decisions, control
runs and their ledger events stay, and the legacy ``/api/fpa`` variance view keeps working (compatibility path).

``FF_BASELINE_ALLOW_YTD_ONLY`` (default on) is the target-setting policy of §7.5: a baseline whose FY outlook is not
released may be accepted for targets only as a qualified ``YTD_ONLY`` reference. Owner decision (13 Nov 2026): FY2026
full year stays explicitly missing and qualified; it is never completed with Nov–Dec figures.
"""

from __future__ import annotations

import os

FLAG = "FF_BASELINE_V1"
YTD_FLAG = "FF_BASELINE_ALLOW_YTD_ONLY"


def _on(name: str, default: str = "1") -> bool:
    return os.environ.get(name, default).strip().lower() not in (
        "0",
        "false",
        "off",
        "no",
    )


def enabled() -> bool:
    return _on(FLAG)


def ytd_only_allowed() -> bool:
    return _on(YTD_FLAG)


def state() -> dict[str, object]:
    on = enabled()
    return {
        "baseline_v1": on,
        "flag": FLAG,
        "status": "ENABLED" if on else "ROLLED_BACK",
        "ytd_only_reference_allowed": ytd_only_allowed(),
        "kept_when_off": [
            "fpa_baseline packages and decisions",
            "Work ledger events",
            "/api/fpa variance view",
        ],
    }
