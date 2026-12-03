"""Harness V3.1 H4 (FF-H4-01): the Chief of Staff asks a question shaped to what it needs — one choice, several, or a
typed answer — instead of exactly four choices; every question has an id, an answer names it, an answer to a closed
question is refused, and the same answer sent again (a double click, a retry) gets the run's result back without
running anything twice. Every answer is recorded with how often it was sent again."""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.messages import AIMessage

from auto_ontology.harness.sidekick import agent as sk
from auto_ontology.harness.sidekick.steps import Steps
from auto_ontology.harness.sidekick.tools import RunBudget, ToolKit
from auto_ontology.harness.tests.test_ff_h3_01_execution_mode import NoModel
from auto_ontology.harness.tests.test_sidekick import call, model, setup  # noqa: F401 — the Sidekick fixture


def _kit(**settings: Any) -> tuple[ToolKit, list[dict[str, Any]]]:
    asked: list[dict[str, Any]] = []

    def ask(payload: dict[str, Any]) -> str:
        asked.append(payload)
        return "the answer"

    cfg = {"interview.enabled": True, "interview.choices": 4, "interview.max_questions": 2, **settings}
    return ToolKit(None, None, Steps(), RunBudget(12, 2), cfg, ask=ask), asked  # type: ignore[arg-type]


@pytest.mark.parametrize(("choices", "multiple", "shape"), [
    (["Last closed month", "Year to date"], False, "choice"),
    (["Upstream", "Refining & Marketing", "Midstream & Corporate"], True, "multi"),
    (None, False, "text"),
])
def test_a_question_takes_the_shape_of_what_is_needed(choices: list[str] | None, multiple: bool, shape: str) -> None:
    kit, asked = _kit()
    assert kit.ask_user("Which period?", choices, multiple) == "The person answered: the answer"
    p = asked[0]
    assert p["answer_type"] == shape and p["choices"] == (choices or [])
    assert p["question_id"].startswith("q_") and len(p["question_id"]) == 18


def test_one_choice_or_more_than_the_maximum_is_sent_back_and_nothing_is_asked() -> None:
    kit, asked = _kit()
    assert "One choice is no question" in kit.ask_user("Which?", ["Only this"])
    assert "at most 4 choices" in kit.ask_user("Which?", [f"Option {i}" for i in range(5)])
    assert asked == [] and kit.budget.used_questions == 0
    assert kit.ask_user("Which?", ["A", "A", "B"]) and asked[0]["choices"] == ["A", "B"]  # duplicates dropped


def _first() -> dict[str, Any]:
    return sk.start("u-energy", "make the variance overview",
                    model=model(call("ask_user", question="Which entities?", choices=["Upstream", "Refining"],
                                     multiple=True)))


def test_an_answer_names_its_question_and_the_same_answer_again_is_not_run_twice(setup) -> None:  # noqa: ANN001, F811
    first = _first()
    q = first["pending"]
    assert q["answer_type"] == "multi" and q["question_id"].startswith("q_")
    done = sk.resume("u-energy", first["thread_id"], "Upstream; Refining", question_id=q["question_id"],
                     model=model(AIMessage(content="Both entities.")))
    assert done["answer"] == "Both entities." and "replayed" not in done
    again = sk.resume("u-energy", first["thread_id"], "Upstream; Refining", question_id=q["question_id"],
                      model=NoModel())  # a double click: no model, the same result
    assert again["replayed"] is True and again["answer"] == "Both entities."
    tenant = sk._context("u-energy", None).tenant_id  # noqa: SLF001
    rec = sk.answers(first["thread_id"], tenant, "u-energy")
    assert [(a["question_id"], a["answer"], a["replays"]) for a in rec] == [
        (q["question_id"], "Upstream; Refining", 1)]


def test_an_answer_to_a_question_that_is_not_open_is_refused(setup) -> None:  # noqa: ANN001, F811
    first = _first()
    with pytest.raises(sk.RunError, match="no longer open"):
        sk.resume("u-energy", first["thread_id"], "Upstream", question_id="q_0000000000000000", model=NoModel())
    with pytest.raises(sk.RunError, match="No such run"):  # another person's run, whatever the id
        sk.resume("u-other", first["thread_id"], "Upstream", question_id=first["pending"]["question_id"],
                  model=NoModel())


def test_an_answer_without_a_question_id_still_works(setup) -> None:  # noqa: ANN001, F811
    first = _first()
    done = sk.resume("u-energy", first["thread_id"], "Upstream", model=model(AIMessage(content="Upstream it is.")))
    assert done["answer"] == "Upstream it is."
