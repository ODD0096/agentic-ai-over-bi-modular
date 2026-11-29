"""Harness V3.1 H3 (FF-H3-03): an agent follows only the skills its task needs, each pinned to a version, and the run
records which (``name@version``). Skills are instructions, never permissions: selection gives no tool."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import pytest
from langchain_core.messages import AIMessage

from auto_ontology.harness.sidekick import crew, direct, team
from auto_ontology.harness.sidekick import agent as sk
from auto_ontology.harness.sidekick import skills as sk_skills
from auto_ontology.harness.tests.test_ff_h3_01_execution_mode import _brain
from auto_ontology.harness.tests.test_ff_h3_02_ai_function import ASK, CASE, OneCall
from auto_ontology.harness.tests.test_sidekick import setup  # noqa: F401 — the Sidekick fixture

FPA = ["Budgeting fpa · benchmark methodology", "Budgeting fpa · budgeting", "Budgeting fpa · finance verification"]


def _v(name: str) -> str:
    return sk_skills.catalogue()[name].version


def test_the_library_skills_are_pinned_to_the_sha256_of_their_text() -> None:
    cat = sk_skills.catalogue()
    assert set(FPA) <= set(cat)
    for n in FPA:
        assert cat[n].version == hashlib.sha256(cat[n].body.encode()).hexdigest()[:12]
        assert cat[n].pinned == f"{n}@{cat[n].version}"
    edited = replace(cat[FPA[1]], body=cat[FPA[1]].body + " (edited)")
    assert sk_skills._version(edited.body) != cat[FPA[1]].version  # noqa: SLF001 — a changed skill is a new version


@pytest.mark.parametrize(("task", "expected"), [
    ("Explain the October operating cost variance against budget", ["Budgeting fpa · budgeting"]),
    ("Benchmark our EBITDA margin against peers", ["Budgeting fpa · benchmark methodology"]),
    ("Check that the balance sheet ties out in the released outlook",
     ["Budgeting fpa · budgeting", "Budgeting fpa · finance verification"]),
    ("Toelichting op de afwijking van de begroting", ["Budgeting fpa · budgeting"]),
    ("hello", []),
])
def test_only_the_skills_a_task_needs_are_selected(task: str, expected: list[str]) -> None:
    assert [s.name for s in sk_skills.select(FPA, task)] == expected


def test_a_skill_without_triggers_is_always_given_and_an_unknown_name_never() -> None:
    insights = next(n for n, v in sk_skills.catalogue().items() if not v.triggers)  # e.g. a report's house style
    assert [s.name for s in sk_skills.select([insights, "No such skill"], "hello")] == [insights]


def test_a_team_agent_is_told_only_its_selected_skills_and_the_run_records_them(monkeypatch) -> None:  # noqa: ANN001
    seen: dict[str, Any] = {}

    class Graph:
        def invoke(self, run: Any, limits: Any) -> dict[str, Any]:  # noqa: ARG002
            return {"messages": [AIMessage(content="Operating cost is 53.2 USD m over budget.")]}

    def fake_agent(**kw: Any) -> Graph:
        seen["prompt"] = kw["system_prompt"]
        return Graph()

    import deepagents

    monkeypatch.setattr(deepagents, "create_deep_agent", fake_agent)
    monkeypatch.setattr(crew, "_member_kit", lambda lead, m, emit: SimpleNamespace(stop=None, steps=SimpleNamespace(items=[])))
    monkeypatch.setattr(crew, "_record", lambda *a, **k: None)
    member = replace(team.BY_ID["variance_commentary"], tools=(), skills=tuple(FPA))
    events: list[dict[str, Any]] = []
    out = crew._run_member(SimpleNamespace(settings={}), member,  # noqa: SLF001
                           "Explain the October operating cost variance", ["Split by field"], None, events.append)
    p = seen["prompt"]
    assert f"Budgeting fpa · budgeting (version {_v(FPA[1])})" in p
    assert "benchmark methodology" not in p and "finance verification" not in p
    assert out["skills"] == [f"{FPA[1]}@{_v(FPA[1])}"]
    done = next(e for e in events if e.get("type") == "agent" and e.get("status") == "done")
    state: dict[str, Any] = {"agents": [{"id": member.id, "status": "working", "skills": []}]}
    crew.fold(state, done)
    assert state["agents"][0]["skills"] == out["skills"]  # kept with the answer, so a reload shows it


def test_the_commentary_function_follows_its_selected_skill_and_the_run_keeps_it(setup, monkeypatch) -> None:  # noqa: ANN001, F811
    _brain(monkeypatch, [CASE])
    monkeypatch.setattr(direct, "_record_commentary", lambda *a, **k: None)
    m = OneCall("Upstream operating cost was 53.2 USD m over budget in October; the cause is not recorded yet.")
    out = sk.start("u-energy", ASK, model=m)
    prompt = m.prompts[0][0]["content"]
    assert f"Budgeting fpa · budgeting (version {_v(FPA[1])})" in prompt and "benchmark methodology" not in prompt
    assert out["skills"] == [f"{FPA[1]}@{_v(FPA[1])}"]
    store = sk._runs()  # noqa: SLF001
    with store.connect() as c:
        row = c.execute(store.sql.SQL("SELECT skills FROM {} WHERE thread_id=%s").format(store.q("sidekick_run")),
                        (out["thread_id"],)).fetchone()
    got = row[0] if not isinstance(row, dict) else row["skills"]
    assert (json.loads(got) if isinstance(got, str) else got) == out["skills"]


def test_a_direct_answer_follows_no_skill(setup, monkeypatch) -> None:  # noqa: ANN001, F811
    from auto_ontology.harness.tests.test_ff_h3_01_execution_mode import FORECASTS, NoModel

    _brain(monkeypatch, FORECASTS)
    out = sk.start("u-energy", "What is the approved forecast for Group EBITDA in December 2026?", model=NoModel())
    assert out["mode"]["mode"] == "DIRECT" and out["skills"] == []
