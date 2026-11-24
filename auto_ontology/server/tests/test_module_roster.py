# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""One registry of a module's agents (owner, 20 Nov 2026: "de agents zijn niet gelijk"): the feature table, the
module card's agent list and the Agent Store read agents_registry.module_roster. One agent per feature, a unique
person each, the scenario chat counted as Youssef's, deprecated agents apart, and tokens and cost only from runs."""

from __future__ import annotations

from types import SimpleNamespace

from auto_ontology.server import agents_registry as reg


class _Stats:
    def __init__(self, rows: dict[str, dict]) -> None:
        self.rows = rows

    def stats(self, tenant_id: str, days: int = 30) -> dict[str, dict]:
        return self.rows


def test_one_agent_per_feature_each_a_unique_person(monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(reg, "STORE", _Stats({}))
    r = reg.module_roster(SimpleNamespace(tenant_id="t"), "budgeting_fpa")
    working = r["agents"]
    figures = [a["figure"] for a in working]
    assert all(figures) and len(figures) == len(set(figures)), figures
    by_feature = {
        a["feature_code"]: a["person"] for a in working if a["kind"] == "feature"
    }
    assert by_feature["01.04"] == "Youssef"
    # the scenario chat is not an agent of its own: its runs are Youssef's
    youssef = next(a for a in working if a["feature_code"] == "01.04")
    assert "budgeting_fpa.scenario_agent" in youssef["ids"]
    assert not any(a["key"] == "reg:budgeting_fpa.scenario_agent" for a in working)
    # nobody deprecated among the working agents
    assert all(a["status"] != "deprecated" for a in working)
    assert {a["key"] for a in r["deprecated"]}.isdisjoint({a["key"] for a in working})


def test_deprecated_agents_are_gone_and_coming_soon_fill_the_features(
    monkeypatch,
) -> None:  # noqa: ANN001
    monkeypatch.setattr(reg, "STORE", _Stats({}))
    assert not any(a.status == "deprecated" for a in reg.module_agents())
    # a past run of a removed agent still has a name in the audit trail
    assert reg.name_of("budgeting_fpa.finance_review") != "budgeting_fpa.finance_review"
    r = reg.module_roster(SimpleNamespace(tenant_id="t"), "budgeting_fpa")
    soon = {a["feature_code"]: a for a in r["coming_soon"]}
    assert set(soon) == {"01.05", "01.06"} and all(
        a["status"] == "coming_soon" for a in soon.values()
    )
    names = [a.person for a in reg.coming_soon()]
    taken = {a["person"] for a in r["agents"]}
    assert len(names) == len(set(names)) and not set(names) & taken


def test_the_gate_refuses_a_coming_soon_agent() -> None:
    from auto_ontology.server.ai_governance import hub

    a = reg.coming_soon()[0]
    assert "coming soon" in (hub.stopped("t", a.id) or "")


def test_tokens_and_cost_come_from_runs_only(monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(
        reg,
        "STORE",
        _Stats(
            {
                "cos.scenario_planning": {
                    "runs": 2,
                    "failed": 0,
                    "tin": 1000,
                    "tout": 1000,
                    "with_tokens": 2,
                    "estimated": 0,
                    "last_run": None,
                },
                "budgeting_fpa.scenario_agent": {
                    "runs": 1,
                    "failed": 0,
                    "tin": 0,
                    "tout": 0,
                    "with_tokens": 0,
                    "estimated": 0,
                    "last_run": None,
                },
            }
        ),
    )
    r = reg.module_roster(SimpleNamespace(tenant_id="t"), "budgeting_fpa")
    youssef = next(a for a in r["agents"] if a["feature_code"] == "01.04")
    assert youssef["runs_30d"] == 3 and youssef["tokens_30d"] == 2000
    assert youssef["cost_30d_usd"] == round(0.005 + 0.025, 4)
    assert (
        "Derived" in youssef["cost_basis"]
        and "1 runs recorded no tokens" in youssef["cost_basis"]
    )
    # an agent with no runs: not recorded, never zero dollars
    other = next(a for a in r["agents"] if a["feature_code"] == "01.01")
    assert other["tokens_30d"] is None and other["cost_30d_usd"] is None
    assert r["total"]["tokens_30d"] == 2000
