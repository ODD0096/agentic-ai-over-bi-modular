"""TS-P0-02 (FF-FF-02): a missing opening balance-sheet line stops the plan; a source row of 0 is a real zero; a line
declared not applicable for an entity is allowed."""

from __future__ import annotations

import pytest

from auto_ontology.server.fpa import data, model
from modules.budgeting_fpa.engine import statements as S

ENTS = [{"entity_id": "E1", "entity_code": "UP"}, {"entity_id": "E2", "entity_code": "RM"}]


def full() -> dict[str, float]:
    return {k: 1.0 for k in S.BS_LINES}


def test_a_complete_opening_balance_sheet_passes() -> None:
    model.check_opening(ENTS, {"E1": full(), "E2": full()}, {}, "2026-10")


def test_one_missing_line_is_named() -> None:
    e1 = full()
    del e1[S.ASSET_LINES[1]]
    with pytest.raises(data.NeedsSetup, match=f"UP: {S.ASSET_LINES[1]}"):
        model.check_opening(ENTS, {"E1": e1, "E2": full()}, {}, "2026-10")


def test_receivables_and_payables_both_missing_do_not_tie_out_quietly() -> None:
    e1 = full()
    ar = "ar"
    ap = "ap"
    del e1[ar], e1[ap]
    with pytest.raises(data.NeedsSetup) as e:
        model.check_opening(ENTS, {"E1": e1, "E2": full()}, {}, "2026-10")
    assert ar in str(e.value) and ap in str(e.value)


def test_a_missing_entity_balance_sheet_is_named() -> None:
    with pytest.raises(data.NeedsSetup, match="RM:"):
        model.check_opening(ENTS, {"E1": full()}, {}, "2026-10")


def test_a_certified_zero_and_a_not_applicable_line_pass() -> None:
    e1, e2 = full(), full()
    e1[S.ASSET_LINES[1]] = 0.0  # a source row of 0: a real zero
    del e2[S.ASSET_LINES[1]]
    model.check_opening(ENTS, {"E1": e1, "E2": e2}, {"E2": [S.ASSET_LINES[1]]}, "2026-10")
