"""Harness V3.1 H3 (FF-H3-01): the Chief of Staff chooses how a question is answered before any model runs.

A read of a certified figure is DIRECT (the Company Brain, written out in code, no agent: journey 01); starting or
deciding a governed process is WORKFLOW (its Workspace or Work, nothing started from chat: COS-05D); everything else
is the AGENT. The run tests use the Sidekick's own fixture (real gateway, real run store, scripted model).
"""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.messages import AIMessage

from auto_ontology.harness.sidekick import direct, mode
from auto_ontology.harness.sidekick import agent as sk
from auto_ontology.harness.tests.test_sidekick import model, setup  # noqa: F401 — the Sidekick fixture

# ------------------------------------------------------------------------------------------------- the choice


@pytest.mark.parametrize(("message", "expected", "kind", "period"), [
    ("What is the approved forecast for Group EBITDA in December 2026?", "DIRECT", "approved_forecast", "2026-12"),
    ("Show me the released outlook EBITDA for 2026-11", "DIRECT", "released_outlook", "2026-11"),
    ("What is the accepted variance on Operating cost in October 2026?", "DIRECT", "variance_case", "2026-10"),
    ("Wat is de vrijgegeven outlook voor EBITDA in november 2026?", "DIRECT", "released_outlook", "2026-11"),
    ("Why is Group EBITDA below budget in October?", "AGENT", None, None),
    ("Compare the approved forecast for Group revenue with the budget", "AGENT", None, None),
    ("Explain the released outlook EBITDA", "AGENT", None, None),
    ("What is the open budget for drilling?", "AGENT", None, None),  # a figure, but no certified object
    ("hello", "AGENT", None, None),
])
def test_a_certified_read_is_direct_and_anything_that_needs_reasoning_is_the_agent(
        message: str, expected: str, kind: str | None, period: str | None) -> None:
    r = mode.resolve(message)
    assert r.mode == expected, r
    if expected == "DIRECT":
        assert r.read.get("kind") == kind and r.read.get("period") == period


@pytest.mark.parametrize(("message", "href", "action"), [
    ("Start the FY2027 budget", "/projects?new=W02", "start"),
    ("Kick off the latest estimate for November", "/projects?new=W05", "start"),
    ("Begin the variance commentary", "/projects?new=W04", "start"),
    ("Start de begroting voor 2027", "/projects?new=W02", "start"),
    ("Approve the latest estimate", "/work", "decide"),
    ("Publish the FY2027 budget", "/work", "decide"),
])
def test_starting_or_deciding_a_process_is_a_workflow_in_its_workspace(message: str, href: str, action: str) -> None:
    r = mode.resolve(message)
    assert r.mode == "WORKFLOW" and r.workflow["href"] == href and r.workflow["action"] == action


def test_a_follow_up_or_a_question_with_screen_context_is_always_the_agent() -> None:
    q = "What is the approved forecast for Group EBITDA in December 2026?"
    assert mode.resolve(q, follow_up=True).mode == "AGENT"
    assert mode.resolve(q, has_context=True).mode == "AGENT"
    assert mode.resolve("Why should we approve the budget?").mode == "AGENT"  # a why is never a workflow pointer


# ------------------------------------------------------------------------------------------------- the DIRECT answer


def _f(metric: str, period: str, value: float | None, *, entity: str = "total:all", unit: str = "USD m",
       state: str = "CERTIFIED", **content: Any) -> dict[str, Any]:
    return {"business_object_id": f"forecast:{metric}:{entity}:{period}", "metric_id": metric, "entity_id": entity,
            "period": period, "unit": unit, "certified_value": value, "source_version": "run:41a2b3c4d5e6f7",
            "certification": state, "approved_by": "u-cfo", "state_message": f"state {state}",
            "content": {"approved_by_name": "Adrian Vossberg", **content}}


class Kit:
    def __init__(self, facts: list[dict[str, Any]]) -> None:
        self.facts, self.results, self.calls = facts, [], []

    def call(self, capability: str, payload: dict[str, Any], **_: Any) -> str:
        self.calls.append((capability, payload))
        self.results.append({"facts": self.facts, "total": len(self.facts), "note": ""})
        return "ok"


FORECASTS = [_f("forecast:Group EBITDA", "2026-12", 1612.44), _f("forecast:Group EBITDA", "2026-11", 1588.0),
             _f("forecast:Upstream EBITDA", "2026-12", 902.5)]


def test_the_direct_answer_is_the_one_metric_named_with_its_version_and_approver(monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(direct, "_name", lambda uid: "Adrian Vossberg")
    kit = Kit(FORECASTS)
    res = mode.resolve("What is the approved forecast for Group EBITDA?")
    text = direct.certified_answer(kit, res, "What is the approved forecast for Group EBITDA?", "en", "t")
    assert kit.calls == [("brain.read", {"kind": "approved_forecast", "limit": 200})]
    assert "1,612.44 USD m" in text and "1,588.00 USD m" in text and "902.50" not in text  # not Upstream EBITDA
    assert text.index("2026-11") < text.index("2026-12")  # months in order
    assert "[brain:forecast:forecast:Group EBITDA:total:all:2026-12]" in text
    assert "Version run:41a2b3c4" in text and "approved by Adrian Vossberg" in text and "no agent" in text


def test_no_value_for_a_fact_that_is_not_certified(monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(direct, "_name", lambda uid: None)
    kit = Kit([_f("forecast:Group EBITDA", "2026-12", None, state="STALE")])
    text = direct.certified_answer(kit, mode.resolve("what is the approved forecast for group ebitda"),
                                   "what is the approved forecast for group ebitda", "en", "t")
    assert "2026-12: *—* · Not current" in text and "state STALE" in text


def test_a_metric_named_ambiguously_or_not_at_all_goes_to_the_agent() -> None:
    q = "What is the approved forecast for EBITDA?"  # Group or Upstream: not for code to guess
    assert direct.certified_answer(Kit(FORECASTS), mode.resolve(q), q, "en", "t") is None
    q = "What is the approved forecast for Brent?"
    assert direct.certified_answer(Kit(FORECASTS), mode.resolve(q), q, "en", "t") is None


def test_the_released_outlook_is_the_group_unless_an_entity_is_named(monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(direct, "_name", lambda uid: "Adrian Vossberg")
    monkeypatch.setattr("auto_ontology.server.fpa.data.hierarchy", lambda t: {"entities": {
        "up": {"entity_name": "Corvane Upstream"}, "dn": {"entity_name": "Corvane Downstream"}}})
    facts = [_f("pl:ebitda", "2026-11", 1_500_250_000.0, entity=e, unit="USD") for e in ("group", "up", "dn")]
    facts[1]["certified_value"] = 800_000_000.0
    q = "What is the released outlook EBITDA for November 2026?"
    assert "1,500.25 USD m" in direct.certified_answer(Kit(facts), mode.resolve(q), q, "en", "t")
    q = "What is the released outlook EBITDA for Upstream in November 2026?"
    text = direct.certified_answer(Kit(facts), mode.resolve(q), q, "en", "t")
    assert "800.00 USD m" in text and "1,500.25" not in text


# ------------------------------------------------------------------------------------------------- the run


class NoModel:
    def bind_tools(self, *a: Any, **k: Any) -> NoModel:  # noqa: ARG002
        raise AssertionError("a DIRECT or WORKFLOW answer calls no model")


def _brain(monkeypatch: pytest.MonkeyPatch, facts: list[dict[str, Any]]) -> None:
    from auto_ontology.harness.sidekick import capabilities as sk_caps

    def read(ctx: Any, inp: Any) -> Any:
        return sk_caps.BrainOut(facts=facts, total=len(facts), note=""), []

    import dataclasses

    from auto_ontology.harness import runtime

    specs = runtime._gateway._specs  # noqa: SLF001 — the fixture's gateway; brain.read reads these facts
    monkeypatch.setitem(specs, "brain.read", dataclasses.replace(specs["brain.read"], handler=read))
    monkeypatch.setattr(direct, "_name", lambda uid: "Adrian Vossberg")


def test_a_direct_run_reads_the_brain_and_starts_no_agent(setup, monkeypatch) -> None:  # noqa: ANN001, F811
    _brain(monkeypatch, FORECASTS)
    out = sk.start("u-energy", "What is the approved forecast for Group EBITDA in December 2026?", model=NoModel())
    assert out["mode"]["mode"] == "DIRECT" and out["team"] == [] and out["pending"] is None
    assert [(s["tool"], s["status"]) for s in out["steps"]] == [("brain.read", "done")]
    assert "1,612.44 USD m" in out["answer"]
    assert out["figure_check"] is None or out["figure_check"]["not_found"] == []


def test_a_workflow_question_points_to_the_workspace_and_starts_nothing(setup) -> None:  # noqa: ANN001, F811
    out = sk.start("u-energy", "Start the FY2027 budget", model=NoModel())
    assert out["mode"]["mode"] == "WORKFLOW" and out["steps"] == [] and out["tools_used"] == []
    assert "</projects?new=W02|open the wizard>" in out["answer"] and "does not start a process" in out["answer"]


def test_no_matching_certified_fact_hands_the_question_to_the_agent(setup, monkeypatch) -> None:  # noqa: ANN001, F811
    _brain(monkeypatch, [])
    out = sk.start("u-energy", "What is the approved forecast for Group EBITDA?",
                   model=model(AIMessage(content="The agent's answer.")))
    assert out["answer"] == "The agent's answer." and out["mode"]["mode"] == "AGENT"
    assert "certified figure matched" in out["mode"]["reason"]


def test_an_administrator_can_switch_direct_answers_off(setup, monkeypatch) -> None:  # noqa: ANN001, F811
    from auto_ontology.harness.sidekick import settings as sk_settings

    monkeypatch.setattr(sk_settings, "values", lambda tenant_id: {**setup, "sidekick.direct_mode": False})
    out = sk.start("u-energy", "Start the FY2027 budget", model=model(AIMessage(content="Agent.")))
    assert out["answer"] == "Agent." and out["mode"]["mode"] == "AGENT"


def test_a_brain_figure_quoted_with_its_own_unit_is_read_and_an_invented_one_is_not() -> None:
    from auto_ontology.harness.sidekick import figure_check

    read = [{"facts": [{"business_object_id": "variance:vc-1", "unit": "USD m", "certified_value": -53.21},
                       {"business_object_id": "outlook:p:group:ebitda:2026-11", "unit": "USD",
                        "certified_value": 1_500_250_000.0}]}]
    ok = figure_check.check("Operating cost is −53.21 USD m; EBITDA 1,500.3 USD m.", read, "q")
    assert ok["not_found"] == []
    assert figure_check.check("Operating cost is −61.70 USD m.", read, "q")["not_found"] == ["-61.70 USD"]
