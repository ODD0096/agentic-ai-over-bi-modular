"""Deterministic engine checks the eval adapter runs (``kind: engine``; modules/_platform/evals/agent_cases.py).

They run the real engine on the engine tests' synthetic two-entity input (``engine/tests.make_input``: cutoff 2026-10,
twelve forward months) -- not a company's live data -- and return ``(passed, detail)``.
"""

from __future__ import annotations

from modules.budgeting_fpa.engine.scenario import Delta, apply_deltas, preview
from modules.budgeting_fpa.engine.statements import EngineInputError, run
from modules.budgeting_fpa.engine.tests import make_input


def three_statements_tie() -> tuple[bool, str]:
    result = run(make_input())
    want = {"bs_balances", "cash_ties"}
    got = {c["control_id"]: c["status"] for c in result.checks}
    ok = all(got.get(k) == "PASS" for k in want)
    return ok, f"controls: {got}"


def closed_months_immutable() -> tuple[bool, str]:
    inp = make_input()
    out = preview(
        inp,
        [
            Delta(
                driver_id="dso_days",
                entity_id="E1",
                period_from="2027-01",
                abs_change=5.0,
                reason="eval",
            )
        ],
    )
    closed = next(
        c for c in out["checks"] if c["control_id"] == "no_closed_period_change"
    )
    try:
        apply_deltas(
            inp, [Delta(driver_id="dso_days", period_from="2026-10", abs_change=5.0)]
        )
        refused = False
    except EngineInputError as exc:
        refused = exc.code == "CLOSED_PERIOD"
    ok = closed["status"] == "PASS" and refused
    return (
        ok,
        f"no_closed_period_change={closed['status']}, delta into a closed month refused={refused}",
    )
