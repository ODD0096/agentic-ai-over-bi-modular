# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""The AI governance hub's kill switches are enforced by the AI gate before a model call (screen audit 20 Nov 2026,
priority 6): a global stop, one agent, and an agent's runtime (the scenario chat stops with Youssef). No database."""

from __future__ import annotations

import uuid

import pytest

from auto_ontology.server import agents_registry, ai_budget
from auto_ontology.server.ai_governance import hub

SW: dict[str, dict] = {}


@pytest.fixture(autouse=True)
def stub(monkeypatch: pytest.MonkeyPatch) -> None:
    SW.clear()
    monkeypatch.setattr(hub, "switches", lambda tid: SW)


def test_nothing_stopped_by_default() -> None:
    assert hub.stopped("t", "cos.scenario_planning") is None
    assert hub.stopped(None, "x") is None


def test_global_stop_and_one_agent() -> None:
    SW["cos.budget_control"] = {"off": True}
    assert hub.stopped("t", "cos.budget_control")
    assert hub.stopped("t", "cos.scenario_planning") is None
    SW["*"] = {"off": True}
    assert "All AI is stopped" in (hub.stopped("t", "anything") or "")


def test_a_runtime_stops_with_the_agent_it_serves() -> None:
    SW["cos.scenario_planning"] = {"off": True}
    assert hub.stopped("t", "budgeting_fpa.scenario_agent")


def test_the_gate_refuses_a_stopped_agent_before_the_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    SW["*"] = {"off": True}
    monkeypatch.setattr(ai_budget, "current", lambda: ("t", "chat"))
    monkeypatch.setattr(
        agents_registry,
        "current",
        lambda explicit_agent=None: agents_registry.RunCtx(agent="x"),
    )
    with pytest.raises(ai_budget.AIStopped):
        ai_budget.GATE.on_llm_start({}, ["hi"], run_id=uuid.uuid4())
