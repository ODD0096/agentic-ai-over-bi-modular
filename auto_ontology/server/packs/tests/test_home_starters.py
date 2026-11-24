"""The empty chat's starter questions: with the Chief of Staff on they show its kinds of work (product owner, 19 Nov 2026)."""

from __future__ import annotations

from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from auto_ontology.server.packs import home


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    seen: list[tuple[str, str]] = []

    def invoke(llm, messages, schema):  # noqa: ANN001, ANN202
        seen.append((messages[0].content, messages[1].content))
        return schema(questions=["a", "b", "c", "d"])

    from auto_ontology.server import ai_budget

    monkeypatch.setattr(home, "invoke_with_structured_output", invoke)
    monkeypatch.setattr(home, "get_llm_client", lambda **k: object())
    monkeypatch.setattr(home, "_db", lambda *a, **k: None)
    monkeypatch.setattr(home.tenantdb, "catalog_version", lambda db: "v1")
    monkeypatch.setattr(home.tenantdb, "schema_text", lambda db: "- fpa_series.group_ebitda_monthly")
    monkeypatch.setattr(ai_budget, "for_tenant", lambda *a, **k: nullcontext())
    from auto_ontology.server.packs import refresh

    monkeypatch.setattr(refresh, "current_stamp", lambda tid: "s1")
    return seen


TENANT = SimpleNamespace(tenant_id="corvane_energy_group", catalog_database="corvane_energy_group", domain_brief="an energy group")


def test_with_the_chief_of_staff_on_the_starters_show_its_kinds_of_work(asked, monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(home, "_chief_of_staff_on", lambda tid: True)
    out = home.suggest(TENANT, [], 4)
    system, ask = asked[-1]
    assert out["kind"] == "chief_of_staff" and out["questions"] == ["a", "b", "c", "d"]
    assert "one of each kind" in ask and "what-if" in ask and "forecast" in ask and "dashboard" in ask
    assert "with one query" not in system


def test_without_it_the_ordinary_starters_stay(asked, monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(home, "_chief_of_staff_on", lambda tid: False)
    assert home.suggest(TENANT, [], 4)["kind"] == "starter"
    assert "with one query" in asked[-1][0]


def test_follow_ups_are_not_changed(asked, monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(home, "_chief_of_staff_on", lambda tid: True)
    assert home.suggest(TENANT, [{"question": "q", "answer": "a"}], 4)["kind"] == "follow_up"


def test_the_agent_grid_shows_three_top_agents_with_their_state_and_questions(monkeypatch) -> None:  # noqa: ANN001
    """Owner, 20 Nov 2026: forecasting, scenario planning, and budgeting with variance, each with three questions
    for the organisation's own data that need the agent's method; a card is off when one of its agents is off."""
    from auto_ontology.harness.sidekick import settings as sk_settings
    from auto_ontology.server import ai_budget
    from auto_ontology.server.packs import refresh

    asked: list[str] = []

    def invoke(llm, messages, schema):  # noqa: ANN001, ANN202
        asked.append(messages[1].content)
        return schema(forecasting=["f1", "f2", "f3", "f4"], scenario=["s1", "s2", "s3"], budget_variance=["b1", "b2", "b3"])

    monkeypatch.setattr(home, "invoke_with_structured_output", invoke)
    monkeypatch.setattr(home, "get_llm_client", lambda **k: object())
    monkeypatch.setattr(home, "_db", lambda *a, **k: None)
    monkeypatch.setattr(home.tenantdb, "catalog_version", lambda db: "v1")
    monkeypatch.setattr(home.tenantdb, "schema_text", lambda db: "- fpa_series.group_ebitda_monthly")
    monkeypatch.setattr(ai_budget, "for_tenant", lambda *a, **k: nullcontext())
    monkeypatch.setattr(refresh, "current_stamp", lambda tid: "s1")
    monkeypatch.setattr(sk_settings, "values", lambda tid: {"team.variance_commentary": False})
    cards = {c["id"]: c for c in home.agent_cards(TENANT)}
    assert list(cards) == ["forecasting", "scenario", "budget_variance"]
    assert cards["forecasting"]["questions"] == ["f1", "f2", "f3"]  # at most three
    assert cards["forecasting"]["on"] and cards["scenario"]["on"]
    assert cards["budget_variance"]["on"] is False  # its variance agent is switched off in Admin
    assert "own method" in asked[0]
