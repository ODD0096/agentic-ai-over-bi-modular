"""Every model call is a registered agent's run: the registry per organisation, the attribution and the recording."""

from __future__ import annotations

import types
from typing import Any

import pytest

from auto_ontology.server import agents_registry, ai_budget


class FakeStore:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def add(self, row: dict[str, Any]) -> None:
        self.rows.append({"id": len(self.rows) + 1, "started_at": "2026-11-12T10:00:00+00:00", **row})

    def runs(self, tenant_id: str, *, agent_id: str | None = None, subject_id: str | None = None,
             limit: int = 100) -> list[dict[str, Any]]:
        return [r for r in self.rows if r["tenant_id"] == tenant_id and (not subject_id or r["subject_id"] == subject_id)
                and (not agent_id or r["agent_id"] == agent_id)][:limit]


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> FakeStore:
    s = FakeStore()
    monkeypatch.setattr(agents_registry, "STORE", s)
    monkeypatch.setenv("AI_BUDGET_ENABLED", "0")
    return s


def test_every_organisation_has_the_platform_agents_and_its_modules_agents() -> None:
    fpa = agents_registry.for_tenant(types.SimpleNamespace(modules=("budgeting_fpa",)))
    bare = agents_registry.for_tenant(types.SimpleNamespace(modules=()))
    ids = {a.id for a in fpa}
    assert {a.id for a in agents_registry.PLATFORM} <= ids
    assert "budgeting_fpa.work_preparer" in ids
    assert not any(a.scope == "budgeting_fpa" for a in bare)
    assert all(a.authority in ("read", "propose") for a in fpa)
    assert len(ids) == len(fpa), "agent ids are unique"


def test_a_call_is_attributed_to_the_block_agent_then_the_given_agent_then_the_code() -> None:
    with agents_registry.acting("tile_analyst", ("tile", "t1"), "u1"):
        ctx = agents_registry.current("budgeting_fpa.work_preparer")
    assert (ctx.agent, ctx.subject_type, ctx.subject_id, ctx.actor) == ("tile_analyst", "tile", "t1", "u1")
    assert agents_registry.current("budgeting_fpa.work_preparer").agent == "budgeting_fpa.work_preparer"
    assert agents_registry.current().agent == agents_registry.UNREGISTERED  # a test module is no agent's code


def test_a_provider_call_is_recorded_as_the_agents_run(store: FakeStore, monkeypatch: pytest.MonkeyPatch) -> None:
    from modules._platform import providers

    class P:
        def complete(self, messages: Any, model: Any = None, max_tokens: int = 0) -> str:
            return "an answer"

    monkeypatch.setattr(providers, "_provider", lambda agent: P())
    with ai_budget.for_tenant("org_a", "work", subject=("work_item", "w1")):
        assert providers.complete({"_id": "budgeting_fpa.work_preparer", "model": "m"},
                                  [{"role": "user", "content": "q" * 40}]) == "an answer"
    (row,) = store.rows
    assert row["tenant_id"] == "org_a" and row["agent_id"] == "budgeting_fpa.work_preparer"
    assert (row["subject_type"], row["subject_id"], row["failed"]) == ("work_item", "w1", False)


def test_a_failed_call_is_recorded_too(store: FakeStore, monkeypatch: pytest.MonkeyPatch) -> None:
    from modules._platform import providers

    class P:
        def complete(self, *a: Any, **k: Any) -> str:
            raise RuntimeError("down")

    monkeypatch.setattr(providers, "_provider", lambda agent: P())
    with ai_budget.for_tenant("org_a", "work", agent="gate_reviewer"), pytest.raises(RuntimeError):
        providers.complete(None, [{"role": "user", "content": "q"}])
    assert store.rows[0]["agent_id"] == "gate_reviewer" and store.rows[0]["failed"] is True


def test_the_runs_show_in_the_work_item_audit_trail(store: FakeStore) -> None:
    from auto_ontology.server.work import items

    agents_registry.record("org_a", "work", agents_registry.RunCtx("work_preparer", "work_item", "w1", "u1"),
                           model="m", input_tokens=10, output_tokens=5, estimated=True, failed=False, duration_ms=3)
    agents_registry.record("org_b", "work", agents_registry.RunCtx("work_preparer", "work_item", "w1", None),
                           model="m", input_tokens=1, output_tokens=1, estimated=True, failed=False, duration_ms=1)
    (ev,) = items.agent_runs("org_a", "w1", None, {"u1": {"name": "Rana Haddad"}})
    assert ev["actor_type"] == "agent" and ev["actor_name"] == "Work preparer"
    assert ev["on_behalf_of"] == "Rana Haddad" and ev["table"] == "ai_agent_run" and ev["tokens"] == 15


def test_default_and_module_agents_and_where_each_runs() -> None:
    assert all(a.kind == "default" and a.public()["implemented"] for a in agents_registry.PLATFORM)
    mods = agents_registry.module_agents()
    assert all(a.kind == "module" for a in mods)
    # deprecated agents are removed from every list (owner, 20 Nov 2026), so a retired module's agents answer nothing;
    # the past runs keep their names through include_deprecated
    assert not any(a.status == "deprecated" for a in mods)
    assert agents_registry.module_agent_id("hse", "tile_analysis") is None
    assert agents_registry.module_agent_id("hse", "deck") is None
    assert any(a.id == "hse.tile_analyst" for a in agents_registry.module_agents(("hse",), include_deprecated=True))


def test_the_admin_catalogue_lists_every_module_agent_with_whether_it_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(agents_registry, "STORE", types.SimpleNamespace(stats=lambda tid: {}))
    cat = agents_registry.catalogue(types.SimpleNamespace(tenant_id="t", display_name="T", modules=("hse",)))
    by = {a["id"]: a for a in cat["agents"]}
    assert "hse.tile_analyst" not in by and "credit_risk.tile_analyst" not in by  # deprecated: not listed
    assert by["chat_assistant"]["kind"] == "default" and by["chat_assistant"]["active"]


def test_a_worker_thread_keeps_the_organisation_and_the_agent() -> None:
    from auto_ontology.utils.context_pool import ContextThreadPoolExecutor

    with ai_budget.for_tenant("org_a", "chat", agent="sql_analyst"), ContextThreadPoolExecutor(max_workers=2) as pool:
        seen = list(pool.map(lambda _: (ai_budget.current(), agents_registry.current().agent), range(3)))
    assert seen == [(("org_a", "chat"), "sql_analyst")] * 3
