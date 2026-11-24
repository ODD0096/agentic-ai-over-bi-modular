"""Feature switches of the Decision Optimization Engine (spec 02 §16.1).

Each capability has its own switch so that the read-only catalog, solving, submission and widgets can be rolled out
and rolled back separately. P1 families (capex cancellation, MILP project selection) stay off and are not offered.

Defaults (owner decision of 13 Nov 2026, recorded in docs/optimization/OPTIMIZATION_CLOSURE.md): read, solve, submit
and widgets are on in this build so that the Head of FP&A can review the P0 capability; every one of them answers a
typed 503 ``NOT_ENABLED`` when set to ``0`` and nothing is deleted. The spec's default (all off) is restored by
setting the four switches to ``0``.
"""

from __future__ import annotations

import os

FLAGS = {
    "v1": ("FF_OPTIMIZATION_V1_ENABLED", True),
    "solve": ("FF_OPTIMIZATION_SOLVE_ENABLED", True),
    "submit": ("FF_OPTIMIZATION_SUBMIT_ENABLED", True),
    "widgets": ("FF_OPTIMIZATION_WIDGETS_ENABLED", True),
    "p1_milp": ("FF_OPTIMIZATION_P1_MILP_ENABLED", False),
    "p1_capex_cancel": ("FF_OPTIMIZATION_P1_CAPEX_CANCEL_ENABLED", False),
}
_OFF = ("0", "false", "off", "no")
_ON = ("1", "true", "on", "yes")


def enabled(name: str = "v1") -> bool:
    env, default = FLAGS[name]
    raw = os.environ.get(env)
    if raw is None:
        on = default
    else:
        v = raw.strip().lower()
        on = v in _ON if not default else v not in _OFF
    if name != "v1" and not enabled("v1"):
        return False
    return on


def state() -> dict[str, object]:
    out = {name: enabled(name) for name in FLAGS}
    return {
        **out,
        "flags": {name: env for name, (env, _d) in FLAGS.items()},
        "status": "ENABLED" if out["v1"] else "ROLLED_BACK",
        "kept_when_off": [
            "the legacy /api/fpa/scenarios/optimize compatibility endpoint",
            "optimization problems, runs, candidates and the audit ledger",
            "the engines",
        ],
    }
