"""Department FTE roll-forward (FIN-05): closing = opening + movements; next month opens at the previous close."""

import pytest

from modules.budgeting_fpa.engine.workforce import WorkforceError, check, rollforward

P = ["2026-11", "2026-12", "2027-01"]


def _plan(**moves):
    return {p: {"hires": 0, "exits": 0, "transfers_in": 0, "transfers_out": 0, **moves.get(p, {})} for p in P}


def test_rollforward_closes_and_reopens():
    out = rollforward({"ops": 10.0}, {"ops": _plan(**{"2026-11": {"hires": 2}, "2026-12": {"exits": 1, "transfers_in": 0.5}})}, P)
    rows = out["ops"]
    assert [r["closing_fte"] for r in rows] == [12.0, 11.5, 11.5]
    assert rows[1]["opening_fte"] == rows[0]["closing_fte"]
    assert check(out)["status"] == "PASS"


def test_missing_month_is_named():
    plan = {"ops": {"2026-11": {"hires": 1}}}
    with pytest.raises(WorkforceError, match="ops: no workforce plan row for 2026-12"):
        rollforward({"ops": 5.0}, plan, P)


def test_negative_closing_refused():
    with pytest.raises(WorkforceError, match="negative"):
        rollforward({"ops": 1.0}, {"ops": _plan(**{"2026-11": {"exits": 2}})}, P)


def test_check_detects_a_broken_row():
    out = rollforward({"ops": 3.0}, {"ops": _plan()}, P)
    out["ops"][1]["closing_fte"] = 4.0
    assert check(out)["status"] == "FAIL"
