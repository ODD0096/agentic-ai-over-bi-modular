"""ADR-14 outside the harness (E12, E13): no model writes SQL in agent tasks, the AI-tile box or the composer.

Product owner, verbatim: "onthoud wel dat de text sql een tool is dat alleen gebruikt moet worden als ik een prompt
stuur in chat over de database". These are the app's own model-written-SQL paths that ran without a chat prompt.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault(
    "ECL_AGENT_TASKS_WORKER", "0"
)  # importing agent_tasks must not start its worker thread

from auto_ontology.server import text_sql_policy  # noqa: E402
from auto_ontology.server.ecl_dashboard import agent_tasks  # noqa: E402
from auto_ontology.server.packs import custom  # noqa: E402


@pytest.mark.parametrize(
    "origin", ["agent_task", "dashboard_tile", "dashboard_composer", "", "scheduled"]
)
def test_only_the_chat_turn_may_have_a_model_write_sql(origin: str) -> None:
    assert not text_sql_policy.allowed(origin)
    with pytest.raises(text_sql_policy.TextSqlRefused) as exc:
        text_sql_policy.require(origin)
    assert exc.value.status_code == 403 and "chat" in exc.value.detail


def test_the_chat_turn_is_allowed() -> None:
    assert text_sql_policy.allowed("user_chat_turn")
    text_sql_policy.require("user_chat_turn")


def test_agent_tasks_never_get_the_sql_tool() -> None:
    perms = {"sql": True, "web": True, "email": False, "reports": True}
    tools = agent_tasks.task_tools(perms)
    assert "sql" not in tools
    assert tools == ["web", "reports"]
    assert "chat" in agent_tasks._tool_labels()["sql"]


def _no_model(*_a, **_k):  # noqa: ANN202
    raise AssertionError("the model or the warehouse was reached")


def test_ai_tile_box_is_refused_before_any_model_or_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(custom.dashboards, "pack_for", _no_model)
    monkeypatch.setattr(custom.tenantdb, "tables", _no_model)
    monkeypatch.setattr(custom.tenantdb, "query", _no_model)
    with pytest.raises(text_sql_policy.TextSqlRefused):
        custom.ai_tile(object(), "u1", "Revenue by month", "", {})  # type: ignore[arg-type]
    with pytest.raises(text_sql_policy.TextSqlRefused):
        custom.ai_tile(
            object(), "u1", "Revenue by month", "", {}, origin="dashboard_composer"
        )  # type: ignore[arg-type]


def test_composer_keeps_existing_tiles_and_skips_model_written_ones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The composer may still pick the organisation's existing tiles; its own questions are not turned into SQL."""
    from auto_ontology.server.packs import library as lib_mod  # noqa: PLC0415
    from auto_ontology.utils import llm_invoke  # noqa: PLC0415

    class Tenant:
        tenant_id, display_name, domain_brief = "t1", "Synthetic Org", ""

    plan = custom.ComposePlan(
        title="Synthetic view", pack_tiles=["d1/t1"], questions=["Revenue by segment"]
    )
    added: list[object] = []
    monkeypatch.setattr(lib_mod, "require_tool", lambda *_a, **_k: None)
    monkeypatch.setattr(
        custom,
        "library",
        lambda _t: {
            "dashboards": [
                {"id": "d1", "tiles": [{"tile_id": "t1", "title": "Revenue"}]}
            ]
        },
    )
    monkeypatch.setattr(llm_invoke, "get_llm_client", lambda **_k: object())
    monkeypatch.setattr(
        llm_invoke, "invoke_with_structured_output", lambda *_a, **_k: plan
    )
    monkeypatch.setattr(custom, "create", lambda *_a, **_k: {"id": 7})
    monkeypatch.setattr(custom, "add_tile", lambda _t, _u, _d, body: added.append(body))
    monkeypatch.setattr(
        custom.dashboards, "pack_for", _no_model
    )  # ai_tile must refuse before reaching this
    out = custom.compose(Tenant(), "u1", "A view of revenue", "", {})  # type: ignore[arg-type]
    assert out["added"] == 1 and [a.source for a in added] == ["pack"]
    assert out["skipped"] == [
        {"question": "Revenue by segment", "reason": text_sql_policy.REFUSAL}
    ]
