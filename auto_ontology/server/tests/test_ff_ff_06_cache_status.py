"""TS-P1-03/04/05 (FF-FF-06): the plan result is recalculated whenever its input changes; a result says whether it is
verified, incomplete or failed a control; a failed control shows no KPI figure."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from auto_ontology.server.fpa import model


def test_the_result_follows_the_input_not_a_timer(monkeypatch: pytest.MonkeyPatch) -> None:
    state = {"tax": 0.2, "runs": 0}
    monkeypatch.setattr(model, "build_input", lambda t, p: {"tax": state["tax"]})
    monkeypatch.setattr(model.S, "input_hash", lambda i: str(i["tax"]))
    monkeypatch.setattr(model.S, "run", lambda i: state.__setitem__("runs", state["runs"] + 1) or i["tax"])
    model.clear()
    assert model.run("t", "P")[1] == 0.2 and model.run("t", "P")[1] == 0.2 and state["runs"] == 1
    state["tax"] = 0.25  # an Admin change within seconds of the last read
    assert model.run("t", "P")[1] == 0.25 and state["runs"] == 2
    model.clear()


def _res(checks: list[dict[str, Any]]) -> Any:
    return SimpleNamespace(checks=checks, ok=all(c["status"] == "PASS" for c in checks))


def _inp(actuals: dict[str, dict[str, Any]]) -> Any:
    return SimpleNamespace(entities=[SimpleNamespace(entity_id=e, actuals=a) for e, a in actuals.items()])


def test_statuses() -> None:
    full = {"E1": {"2026-09": {"revenue": 1}}, "E2": {"2026-09": {"revenue": 2}}}
    assert model.status(_inp(full), _res([{"control_id": "bs_ties", "status": "PASS"}]))["status"] == "VERIFIED"
    gap = {"E1": {"2026-09": {"revenue": 1}}, "E2": {}}
    st = model.status(_inp(gap), _res([]))
    assert st["status"] == "INCOMPLETE" and st["missing"] == ["E2 2026-09"]
    bad = model.status(_inp(full), _res([{"control_id": "bs_ties", "status": "FAIL"}]))
    assert bad == {"status": "FAILED_CONTROL", "failed": ["bs_ties"], "missing": []}
