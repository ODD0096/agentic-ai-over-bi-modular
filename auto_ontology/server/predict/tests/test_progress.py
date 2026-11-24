"""The step ribbon follows one prediction (progress.py): done steps, then the first one not done is current."""

from __future__ import annotations

from auto_ontology.server.predict import progress


def _f(
    status: str = "draft",
    exps: list[str] | None = None,
    vers: list[str] | None = None,
    deployed: bool = False,
    widgets: int = 0,
) -> dict:
    return {
        "spec": {"id": 1, "name": "Fleet diesel", "status": status},
        "experiments": exps or [],
        "versions": vers or [],
        "deployed": deployed,
        "widgets": widgets,
    }


def _states(f: dict) -> list[str]:
    return [s["state"] for s in progress.steps(f)]


def test_a_draft_specification_is_at_configure() -> None:
    assert _states(_f()) == ["done", "current", "todo", "todo", "todo"]


def test_an_approved_spec_with_candidates_only_is_at_test() -> None:
    st = progress.steps(_f("approved", ["done"], ["candidate", "candidate"]))
    assert [s["state"] for s in st] == ["done", "done", "current", "todo", "todo"]
    assert st[2]["detail"] == "1 experiment(s) run; no version submitted yet."


def test_a_submitted_version_moves_it_to_approvals_and_production_to_publish() -> None:
    assert _states(_f("approved", ["done"], ["submitted"])) == [
        "done",
        "done",
        "done",
        "current",
        "todo",
    ]
    st = progress.steps(_f("approved", ["done"], ["deployed"], deployed=True))
    assert [s["state"] for s in st] == ["done", "done", "done", "done", "current"]
    assert st[4]["detail"] == "Ready to publish."
    assert (
        _states(_f("approved", ["done"], ["deployed"], deployed=True, widgets=2))
        == ["done"] * 5
    )
