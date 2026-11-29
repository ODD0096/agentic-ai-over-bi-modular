"""Harness V3.1 H3 (FF-H3-02): AI_FUNCTION — a draft commentary on one certified variance is one bounded call of the
Variance & Commentary Agent, with no tools and no loop, from the certified fact only. Its figures are checked in code;
a draft naming a figure the fact does not hold is not shown. Nothing is saved. The run tests use the Sidekick fixture.
"""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.messages import AIMessage

from auto_ontology.harness.sidekick import direct, mode
from auto_ontology.harness.sidekick import agent as sk
from auto_ontology.harness.tests.test_ff_h3_01_execution_mode import NoModel, _brain
from auto_ontology.harness.tests.test_sidekick import model, setup  # noqa: F401 — the Sidekick fixture

ASK = "Draft commentary on the accepted variance for Upstream operating cost in October 2026"
CASE = {"business_object_id": "variance:vc-2026-10-up-operating-cost", "metric_id": "variance_vs_budget:Operating cost",
        "entity_id": "up", "period": "2026-10", "unit": "USD m", "certified_value": -53.21,
        "source_version": "76733ab1680734c9", "certification": "CERTIFIED", "approved_by": "u-head",
        "content": {"line": "Operating cost", "entity_name": "Corvane Upstream", "actual": -507.07, "budget": -453.86,
                    "comparison_name": "Budget FY26 v4", "why_material": "USD 53.2 m > USD 5 m and 11.7% of budget > 5%",
                    "commentary": "By field: Field B 21.3 and Field A 17.0 over.",
                    "reasons": [{"driver": "Field B Operations", "status": "unexplained"}]}}


@pytest.mark.parametrize(("message", "expected"), [
    (ASK, "AI_FUNCTION"),
    ("Write the variance commentary for Upstream operating cost", "AI_FUNCTION"),
    ("Schrijf een toelichting op de afwijking van operating cost in oktober 2026", "AI_FUNCTION"),
    ("Why is the operating cost variance so large? Draft a comment", "AGENT"),  # a why needs the investigation
    ("Begin the variance commentary", "WORKFLOW"),  # starting WS4 is still its Workspace's
])
def test_a_draft_commentary_on_a_variance_is_an_ai_function(message: str, expected: str) -> None:
    r = mode.resolve(message)
    assert r.mode == expected, r
    if expected == "AI_FUNCTION":
        assert r.read["kind"] == "variance_case"
    assert mode.resolve(ASK).read == {"kind": "variance_case", "period": "2026-10"}


class OneCall:
    """A model that answers once and records what it was given; binding tools is a defect for an AI function."""

    def __init__(self, text: str) -> None:
        self.text, self.prompts = text, []

    def bind_tools(self, *a: Any, **k: Any) -> Any:  # noqa: ARG002
        raise AssertionError("an AI function has no tools")

    def invoke(self, messages: list[dict[str, str]]) -> AIMessage:
        self.prompts.append(messages)
        assert len(self.prompts) == 1, "one bounded call"
        return AIMessage(content=self.text)


def test_the_agent_writes_once_from_the_certified_fact_and_nothing_is_saved(setup, monkeypatch) -> None:  # noqa: ANN001, F811
    _brain(monkeypatch, [CASE])
    recorded: list[Any] = []
    monkeypatch.setattr(direct, "_record_commentary", lambda *a, **k: recorded.append(k))
    m = OneCall("Upstream operating cost was USD 53.2 m over budget in October, unfavourable: actual 507.1 m against "
                "453.9 m. Field B 21.3 and Field A 17.0 led it; the cause is not recorded yet.")
    out = sk.start("u-energy", ASK, model=m)
    assert out["mode"]["mode"] == "AI_FUNCTION" and out["team"] == []
    assert [(s["tool"], s["status"]) for s in out["steps"]] == [
        ("brain.read", "done"), ("ai_function.variance_commentary", "done")]
    prompt = m.prompts[0][0]["content"]
    assert '"variance": -53.21' in prompt and "Field B Operations" in prompt and "never invent" in prompt
    assert "Field B 21.3" in out["answer"] and "[brain:variance:vc-2026-10-up-operating-cost]" in out["answer"]
    assert "*-53.21 USD m*" in out["answer"] and "nothing is saved" in out["answer"]
    assert out["figure_check"]["not_found"] == [] and recorded == [{"failed": False}]


def test_a_draft_with_a_figure_not_in_the_fact_is_not_shown(setup, monkeypatch) -> None:  # noqa: ANN001, F811
    _brain(monkeypatch, [CASE])
    monkeypatch.setattr(direct, "_record_commentary", lambda *a, **k: None)
    out = sk.start("u-energy", ASK, model=OneCall("Operating cost was 62.4 USD m over budget."))
    assert "62.4" in out["answer"] and "not shown" in out["answer"]
    assert "over budget." not in out["answer"]  # the draft's own sentence is withheld
    assert out["steps"][-1]["status"] == "failed"


def test_no_single_certified_variance_hands_the_question_to_the_agent(setup, monkeypatch) -> None:  # noqa: ANN001, F811
    _brain(monkeypatch, [{**CASE, "certification": "STALE", "certified_value": None}])
    out = sk.start("u-energy", ASK, model=model(AIMessage(content="The investigation.")))
    assert out["answer"] == "The investigation." and out["mode"]["mode"] == "AGENT"


def test_an_entity_named_without_a_fact_is_not_read_as_another(setup, monkeypatch) -> None:  # noqa: ANN001, F811
    _brain(monkeypatch, [CASE])
    monkeypatch.setattr("auto_ontology.server.fpa.data.hierarchy", lambda t: {"entities": {
        "up": {"entity_name": "Corvane Upstream"}, "dn": {"entity_name": "Corvane Refining"}}})
    out = sk.start("u-energy", "Draft commentary on the Refining operating cost variance",
                   model=model(AIMessage(content="The investigation.")))
    assert out["mode"]["mode"] == "AGENT"  # not Upstream's case


def test_at_its_cost_limit_the_commentary_agent_is_not_called(setup, monkeypatch) -> None:  # noqa: ANN001, F811
    from auto_ontology.harness.sidekick import runtime

    _brain(monkeypatch, [CASE])
    monkeypatch.setattr(runtime, "over_limit", lambda t, a, c: "its daily cost limit is reached"
                        if a == "variance_commentary" else None)
    out = sk.start("u-energy", ASK, model=model(AIMessage(content="The lead answers.")))
    assert out["mode"]["mode"] == "AGENT"


def test_a_direct_read_still_calls_no_model(setup, monkeypatch) -> None:  # noqa: ANN001, F811
    _brain(monkeypatch, [CASE])
    out = sk.start("u-energy", "What is the accepted variance on Upstream operating cost in October 2026?",
                   model=NoModel())
    assert out["mode"]["mode"] == "DIRECT" and "*-53.21 USD m*" in out["answer"]


def test_an_amount_of_the_accepted_text_may_be_quoted_with_the_facts_unit() -> None:
    from auto_ontology.harness.sidekick import figure_check

    read = [{"facts": [CASE]}, direct._accepted_figures(CASE)]  # noqa: SLF001
    assert figure_check.check("Field B was 21.3 USD m over, Field A 17.0.", read, "q")["not_found"] == []
    assert figure_check.check("Field B was 24.3 USD m over.", read, "q")["not_found"] == ["24.3 USD"]
