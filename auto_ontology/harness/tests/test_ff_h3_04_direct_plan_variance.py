"""Harness V3.1 H3 (FF-H3-04): DIRECT reads of the plan's full-year KPIs (``fpa.plan.read``) and of the dashboard's
variance result (``variance.read``) — typed engine reads written out in code, no model. The plan answer says whether
the Company Brain certifies it; the variance answer says it gives working figures, not certified ones."""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from auto_ontology.harness.sidekick import agent as sk
from auto_ontology.harness.sidekick import direct, mode
from auto_ontology.harness.tests.test_ff_h3_01_execution_mode import NoModel
from auto_ontology.harness.tests.test_sidekick import setup  # noqa: F401 — the Sidekick fixture

PLAN = {"plan_id": "plan-00003", "reason": "the released (published) outlook for FY2026", "status": "VERIFIED",
        "input_hash": "1107a38a4bc78f5834d5e4840b2415f1", "periods": ["2026-11", "2026-12", "2027-10"],
        "certification": {"state": "CERTIFIED", "message": "The Company Brain holds this value at this version.",
                          "business_object_id": "outlook:plan-00003:group:ebitda"}}
KPIS = {"ebitda_fy": 18717592310.04, "ebitda_margin_fy_pct": 54.0827, "revenue_fy": 34609183477.24}


def _line(label: str, eid: str, metric: str, budget: float, py: float, fc: float, unit: str = "USD m") -> dict:
    return {"ref": f"fpa-performance#tree:{metric}|e:{eid}", "level": 0, "metric": metric, "label": label, "unit": unit,
            "variances": [{"comparison": "budget", "variance": budget}, {"comparison": "prior_year", "variance": py},
                          {"comparison": "forecast", "variance": fc}]}


VARIANCE = {"period": {"key": "ytd", "label": "YTD", "from": "2026-01-01", "to": "2026-10-31"},
            "comparisons": [{"key": "budget", "label": "Budget", "version": {"name": "Budget FY26 v4", "status": "locked"}},
                            {"key": "forecast", "label": "Forecast",
                             "version": {"name": "Last Approved Forecast (Oct)", "status": "published"}}],
            "entities": [_line("Upstream", "up", "EBITDA", 375.0, 480.2, 22.4),
                         _line("Refining & Marketing", "dn", "EBITDA", -84.0, 45.852, 0.067),
                         _line("Upstream", "up", "Operating cost", -53.2, -20.1, -3.3)]}


# ------------------------------------------------------------------------------------------------- the choice


@pytest.mark.parametrize(("message", "read"), [
    ("What is the full-year EBITDA in the plan?", {"source": "plan", "kpi": "ebitda_fy"}),
    ("What is the FY EBITDA margin in the released outlook?", {"source": "plan", "kpi": "ebitda_margin_fy_pct"}),
    ("Wat is de omzet voor het volledig jaar in het plan?", {"source": "plan", "kpi": "revenue_fy"}),
    ("What is Upstream EBITDA against budget year to date?",
     {"source": "variance", "period": "ytd", "comparison": "budget"}),
    ("What is the variance vs forecast last month?", {"source": "variance", "period": "mom", "comparison": "forecast"}),
])
def test_a_plan_kpi_or_a_variance_question_is_a_direct_read(message: str, read: dict) -> None:
    r = mode.resolve(message)
    assert r.mode == "DIRECT" and r.read == read, r


@pytest.mark.parametrize("message", [
    "Why is Upstream EBITDA against budget?",  # a why
    "What is the revenue variance for Refining in October 2026?",  # a month the dashboard's periods do not name
    "Compare Upstream with Refining",
])
def test_a_why_or_a_named_month_is_still_the_agent(message: str) -> None:
    assert mode.resolve(message).mode == "AGENT"


def test_an_accepted_variance_is_still_the_company_brain() -> None:
    r = mode.resolve("What is the accepted variance on Upstream operating cost in October 2026?")
    assert r.read == {"kind": "variance_case", "period": "2026-10"}


# ------------------------------------------------------------------------------------------------- the answers


class Kit:
    def __init__(self, out: dict[str, Any] | None) -> None:
        self.out, self.results, self.calls = out, [], []

    def call(self, capability: str, payload: dict[str, Any], **_: Any) -> str:
        self.calls.append((capability, payload))
        if self.out is not None:
            self.results.append(self.out)
        return "ok"


@pytest.fixture(autouse=True)
def entities(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("auto_ontology.server.fpa.data.hierarchy", lambda t: {"entities": {
        "up": {"entity_name": "Corvane Upstream"}, "dn": {"entity_name": "Corvane Refining & Marketing"}}})


def test_the_plan_answer_gives_the_kpi_its_plan_status_hash_and_certification() -> None:
    kit = Kit({"plan": PLAN, "result": {"kpis": KPIS}})
    text = direct.plan_answer(kit, mode.resolve("What is the full-year EBITDA in the plan?"),
                              "What is the full-year EBITDA in the plan?", "en", "t")
    assert kit.calls == [("fpa.plan.read", {"part": "kpis"})]
    assert "*EBITDA, the group, plan horizon 2026-11 – 2027-10:* *18,717.6 USD m*" in text
    assert "plan-00003" in text and "Verified" in text and "input 1107a38a4bc7" in text
    assert "Company Brain: Certified" in text and "no agent was started" in text
    from auto_ontology.harness.sidekick import figure_check

    assert figure_check.check(text, kit.results, "q")["not_found"] == []


def test_a_plan_for_one_entity_says_only_the_group_is_certified_and_a_failed_control_gives_no_figure() -> None:
    q = "What is the full-year revenue for Upstream in the plan?"
    kit = Kit({"plan": {**PLAN, "certification": None}, "result": {"kpis": KPIS}})
    text = direct.plan_answer(kit, mode.resolve(q), q, "en", "t")
    assert kit.calls[0][1] == {"part": "kpis", "entity": "up"} and "only the group outlook is certified" in text
    failed = Kit({"plan": {**PLAN, "status": "FAILED_CONTROL"}, "result": {"kpis": None}})
    text = direct.plan_answer(failed, mode.resolve(q), q, "en", "t")
    assert "no figure: a control of the plan failed" in text and "USD m" not in text


def test_a_plan_the_person_may_not_read_goes_to_the_agent() -> None:
    q = "What is the full-year EBITDA in the plan?"
    assert direct.plan_answer(Kit(None), mode.resolve(q), q, "en", "t") is None


def test_the_variance_answer_gives_the_line_named_against_the_comparison_named_as_working_figures() -> None:
    q = "What is Upstream EBITDA against budget year to date?"
    kit = Kit({"facts": [], "result": VARIANCE})
    text = direct.variance_answer(kit, mode.resolve(q), q, "en")
    assert kit.calls == [("variance.read", {"period": "ytd"})]
    assert "Upstream: vs budget *+375.0 USD m* · [fpa-performance#tree:EBITDA|e:up]" in text
    assert "Refining" not in text and "prior year" not in text  # only the line and comparison asked
    assert "Budget FY26 v4 (locked)" in text and "not certified" in text and "accepted in WS4" in text
    from auto_ontology.harness.sidekick import figure_check

    assert figure_check.check(text, kit.results, q)["not_found"] == []


def test_no_entity_named_gives_every_entity_and_all_comparisons() -> None:
    q = "What is the EBITDA variance year to date?"
    text = direct.variance_answer(Kit({"facts": [], "result": VARIANCE}), mode.resolve(q), q, "en")
    assert "Upstream: vs budget *+375.0 USD m*, vs prior year +480.2 USD m, vs forecast +22.4 USD m" in text
    assert "Refining & Marketing: vs budget *-84.0 USD m*" in text and "Operating cost" not in text


def test_a_metric_the_result_does_not_hold_goes_to_the_agent() -> None:
    q = "What is the Upstream lifting cost variance year to date?"  # not a line of the result
    assert direct.variance_answer(Kit({"facts": [], "result": {**VARIANCE, "entities": [
        VARIANCE["entities"][2]]}}), mode.resolve(q), q, "en") is None


# ------------------------------------------------------------------------------------------------- the run


def _cap(monkeypatch: pytest.MonkeyPatch, cap: str, out: Any) -> None:
    from auto_ontology.harness import runtime
    from auto_ontology.harness.sidekick import capabilities as sk_caps

    model = {"fpa.plan.read": sk_caps.PlanOut, "variance.read": sk_caps.VarianceOut}[cap]
    specs = runtime._gateway._specs  # noqa: SLF001
    monkeypatch.setitem(specs, cap, dataclasses.replace(specs[cap], handler=lambda ctx, inp: (model(**out), []),
                                                        availability=None))


def test_plan_and_variance_runs_call_no_model(setup, monkeypatch) -> None:  # noqa: ANN001, F811
    _cap(monkeypatch, "fpa.plan.read", {"plan": PLAN, "result": {"kpis": KPIS}})
    _cap(monkeypatch, "variance.read", {"facts": [], "result": VARIANCE})
    out = sk.start("u-energy", "What is the full-year EBITDA in the plan?", model=NoModel())
    assert out["mode"]["task_type"] == "plan_read" and [s["tool"] for s in out["steps"]] == ["fpa.plan.read"]
    assert "18,717.6 USD m" in out["answer"] and out["figure_check"]["not_found"] == []
    out = sk.start("u-energy", "What is Upstream EBITDA against budget year to date?", model=NoModel())
    assert out["mode"]["task_type"] == "variance_read" and [s["tool"] for s in out["steps"]] == ["variance.read"]
    assert "+375.0 USD m" in out["answer"] and out["figure_check"]["not_found"] == []
