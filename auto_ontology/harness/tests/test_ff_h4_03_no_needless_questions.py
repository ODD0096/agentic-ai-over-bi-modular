"""Harness V3.1 H4 (FF-H4-03): what the person already named — the period, the entity, the version — is not asked
again. Before, this was a line in the lead's instructions only; now ``ask_user`` refuses such a question in code, says
what was named, and the run goes on with it. A question about something not named is asked as before."""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage

from auto_ontology.harness.sidekick import agent as sk
from auto_ontology.harness.sidekick import known
from auto_ontology.harness.tests.test_ff_h4_01_contextual_questions import _kit
from auto_ontology.harness.tests.test_sidekick import call, model, setup  # noqa: F401 — the Sidekick fixture


@pytest.fixture(autouse=True)
def entities(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(known, "_entity_names", lambda t: ["upstream", "refining & marketing"])


@pytest.mark.parametrize(("message", "expected"), [
    ("Make the variance overview for October 2026", {"period": "2026-10"}),
    ("Make the variance overview for the group, year to date, against budget",
     {"period": "year to date", "entity": "the group", "version": "against budget"}),
    ("Maak het overzicht voor Upstream, vorige maand", {"period": "vorige maand", "entity": "upstream"}),
    ("Make the variance overview", {}),
])
def test_what_the_person_named_is_read_from_their_words(message: str, expected: dict[str, str]) -> None:
    assert known.named(message, "t") == expected


@pytest.mark.parametrize(("question", "asks"), [
    ("Which period should it cover?", {"period"}),
    ("Which period and scope (compared with budget)?", {"period", "entity", "version"}),
    ("Who should own the deck?", set()),  # an owner or a format is not one of the three
])
def test_what_a_question_asks_about(question: str, asks: set[str]) -> None:
    assert known.asks_about(question) == asks


def test_a_question_about_what_was_named_is_refused_and_nothing_is_asked() -> None:
    kit, asked = _kit()
    kit.message = "Make the variance overview for October 2026"
    out = kit.ask_user("Which period should the overview cover?", ["Last month", "Year to date"])
    assert out == "Do not ask: the person already named the period (2026-10). Go on with that."
    assert asked == [] and kit.budget.used_questions == 0
    assert [(s.tool, s.status) for s in kit.steps.items] == [("ask_user", "refused")]
    assert "already named the period (2026-10)" in kit.steps.items[0].detail


def test_a_question_partly_about_what_was_named_is_narrowed_to_the_rest() -> None:
    kit, asked = _kit()
    kit.message = "Variance overview for Upstream"
    out = kit.ask_user("Which period and entity?", ["Last month", "YTD"])
    assert out.startswith("Do not ask about what the person already named (the entity (upstream))")
    assert "Ask only about the period" in out and asked == []
    kit.ask_user("Which period?", ["Last month", "YTD"])  # the narrowed question is asked
    assert [a["question"] for a in asked] == ["Which period?"]


def test_without_anything_named_the_question_is_asked() -> None:
    kit, asked = _kit()
    kit.message = "Make the variance overview"
    kit.ask_user("Which period?", ["Last month", "YTD"])
    assert len(asked) == 1


def test_a_run_that_names_the_period_goes_on_without_pausing(setup) -> None:  # noqa: ANN001, F811
    out = sk.start("u-energy", "Make the variance overview for October 2026", model=model(
        call("ask_user", question="Which period should it cover?", choices=["October", "YTD"]),
        AIMessage(content="October 2026 overview.")))
    assert out["pending"] is None and out["answer"] == "October 2026 overview."
    assert any(s["tool"] == "ask_user" and s["status"] == "refused" for s in out["steps"])


def test_the_answer_to_an_earlier_question_counts_as_named(setup) -> None:  # noqa: ANN001, F811
    first = sk.start("u-energy", "Make the variance overview", model=model(
        call("ask_user", question="Which period?", choices=["October 2026", "Year to date"])))
    q = first["pending"]
    done = sk.resume("u-energy", first["thread_id"], "October 2026", question_id=q["question_id"], model=model(
        call("ask_user", question="And which month exactly?", choices=["September", "October"]),
        AIMessage(content="October it is.")))
    assert done["pending"] is None and done["answer"] == "October it is."
