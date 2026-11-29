"""TS-P0-04 (FF-FF-04): a released plan version is read from its pinned input; a draft is assembled from today's data."""

from __future__ import annotations

from typing import Any

import pytest

from auto_ontology.server.fpa import model


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    w: dict[str, Any] = {"status": "draft", "snap": None, "assembled": 0}

    class Inp:
        cutoff = "2026-10"

        def to_dict(self) -> dict[str, Any]:
            return {"n": w["assembled"]}

    def q(sql: str, args: Any = (), one: bool = False) -> Any:
        if sql.startswith("SELECT id, status FROM fpa_plan"):
            return {"id": "P", "status": w["status"]}
        if "FROM fpa_plan_snapshot" in sql:
            return w["snap"]
        if sql.startswith("INSERT INTO fpa_plan_snapshot"):
            w["snap"] = w["snap"] or {"input": args[2]}
            return None
        raise AssertionError(sql)

    def assemble(_t: str, _p: str) -> Inp:
        w["assembled"] += 1
        return Inp()

    monkeypatch.setattr(model.store, "q", q)
    monkeypatch.setattr(model.store, "j", lambda x: x)
    monkeypatch.setattr(model, "_assemble", assemble)
    monkeypatch.setattr(model.S, "input_hash", lambda i: "h")
    monkeypatch.setattr(model.S.ModelInput, "from_dict", classmethod(lambda cls, d: d))
    return w


def test_a_draft_is_assembled_each_time_and_never_pinned(world: dict[str, Any]) -> None:
    model.build_input("t", "P")
    model.build_input("t", "P")
    assert world["assembled"] == 2 and world["snap"] is None


@pytest.mark.parametrize("status", ["approved", "published", "superseded"])
def test_a_released_version_is_pinned_once_and_then_read_from_the_pin(world: dict[str, Any], status: str) -> None:
    world["status"] = status
    model.build_input("t", "P")
    assert model.build_input("t", "P") == {"n": 1} and world["assembled"] == 1
