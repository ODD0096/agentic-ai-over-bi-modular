"""Per-organisation AI limits: every model call through a client built by llm_invoke passes the AI gate, which counts
it for the organisation of the ``for_tenant`` block, refuses it over the day's budget with a message (never a 500),
and caps concurrent calls per organisation and per process. The usage store is replaced in memory; the last test
checks the Postgres store itself when the database is reachable."""

from __future__ import annotations

import threading
import time
import uuid
from datetime import date
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import FakeListChatModel, FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel

from auto_ontology.server import ai_budget
from auto_ontology.utils import llm_invoke


class MemStore:
    def __init__(self) -> None:
        self.rows: dict[tuple[str, date, str], dict[str, Any]] = {}
        self.over: dict[str, dict[str, Any]] = {}

    def usage(self, tenant_id: str, day: date, interactive: bool) -> tuple[int, int]:
        rs = [r for (t, d, f), r in self.rows.items()
              if t == tenant_id and d == day and (f in ai_budget.INTERACTIVE) == interactive]
        return sum(r["calls"] for r in rs), sum(r["input_tokens"] + r["output_tokens"] for r in rs)

    def record(self, tenant_id: str, day: date, feature: str, *, input_tokens: int, output_tokens: int,
               estimated: bool, failed: bool, cost: float) -> None:
        r = self.rows.setdefault((tenant_id, day, feature), {
            "day": day, "feature": feature, "calls": 0, "failed_calls": 0, "input_tokens": 0, "output_tokens": 0,
            "estimated_calls": 0, "est_cost": 0.0})
        r["calls"] += 1
        r["failed_calls"] += int(failed)
        r["input_tokens"] += input_tokens
        r["output_tokens"] += output_tokens
        r["estimated_calls"] += int(estimated)
        r["est_cost"] += cost

    def overrides(self, tenant_id: str) -> dict[str, Any]:
        return dict(self.over.get(tenant_id, {}))

    def report(self, tenant_id: str, since: date) -> list[dict[str, Any]]:
        return [dict(r) for (t, d, _f), r in sorted(self.rows.items(), key=lambda kv: (kv[0][1], kv[0][2]))
                if t == tenant_id and d >= since]

    def get(self, tenant_id: str, feature: str) -> dict[str, Any]:
        return self.rows[(tenant_id, ai_budget._today(), feature)]


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> MemStore:
    s = MemStore()
    monkeypatch.setattr(ai_budget, "STORE", s)
    for k in ("AI_TENANT_DAILY_CALLS", "AI_TENANT_DAILY_TOKENS", "AI_CHAT_DAILY_CALLS", "AI_CHAT_DAILY_TOKENS",
              "AI_TENANT_MAX_INFLIGHT", "LLM_MAX_INFLIGHT", "AI_BUDGET_ENABLED", "AI_UNATTRIBUTED_DAILY_CALLS"):
        monkeypatch.delenv(k, raising=False)
    ai_budget._reset_for_tests()
    yield s
    ai_budget._reset_for_tests()


def _model(n: int = 10, text: str = "four") -> FakeListChatModel:
    return FakeListChatModel(responses=[text] * n, callbacks=[ai_budget.GATE])


def test_clients_built_by_llm_invoke_carry_the_gate() -> None:
    client = llm_invoke._build_client(model="openai/x", api_key="k", base_url="http://example.invalid/v1",
                                      temperature=0, max_tokens=10)
    assert ai_budget.GATE in (client.callbacks or [])


def test_a_call_is_counted_for_the_organisation_and_feature(store: MemStore) -> None:
    with ai_budget.for_tenant("demo_mena_energy_001", "tile_analysis"):
        assert _model(text="x" * 40).invoke([HumanMessage(content="y" * 400)]).content == "x" * 40
    r = store.get("demo_mena_energy_001", "tile_analysis")
    assert r["calls"] == 1 and r["failed_calls"] == 0
    assert r["estimated_calls"] == 1 and r["input_tokens"] == 100 and r["output_tokens"] == 10
    assert r["est_cost"] > 0


def test_reported_tokens_win_over_the_estimate(store: MemStore) -> None:
    msg = AIMessage(content="ok", usage_metadata={"input_tokens": 1234, "output_tokens": 56, "total_tokens": 1290})
    llm = FakeMessagesListChatModel(responses=[msg], callbacks=[ai_budget.GATE])
    with ai_budget.for_tenant("sahra_gulf_bank", "deck"):
        llm.invoke("hello")
    r = store.get("sahra_gulf_bank", "deck")
    assert (r["input_tokens"], r["output_tokens"], r["estimated_calls"]) == (1234, 56, 0)


def test_a_call_outside_a_tenant_block_is_unattributed_and_capped(store: MemStore, monkeypatch) -> None:
    monkeypatch.setenv("AI_UNATTRIBUTED_DAILY_CALLS", "1")
    llm = _model()
    llm.invoke("a")
    assert store.get(ai_budget.UNATTRIBUTED, "other")["calls"] == 1
    with pytest.raises(ai_budget.AIBudgetExceeded):
        llm.invoke("b")


def test_over_budget_is_refused_with_the_friendly_message_and_not_sent(store: MemStore, monkeypatch) -> None:
    monkeypatch.setenv("AI_TENANT_DAILY_CALLS", "2")
    llm = _model()
    with ai_budget.for_tenant("demo_mena_energy_001", "tile_analysis"):
        llm.invoke("1")
        llm.invoke("2")
        with pytest.raises(ai_budget.AIBudgetExceeded) as err:
            llm.invoke("3")
    assert str(err.value) == "Your organisation reached today's AI limit; it resets at 00:00 UTC."
    assert err.value.status_code == 429
    assert store.get("demo_mena_energy_001", "tile_analysis")["calls"] == 2  # the refused call was never sent
    # another organisation is not affected
    with ai_budget.for_tenant("sahra_gulf_bank", "tile_analysis"):
        llm.invoke("4")


def test_the_token_budget_is_enforced_too(store: MemStore, monkeypatch) -> None:
    monkeypatch.setenv("AI_TENANT_DAILY_TOKENS", "50")
    with ai_budget.for_tenant("t1", "refresh"):
        _model().invoke("z" * 400)  # ~100 tokens: over from here on
        with pytest.raises(ai_budget.AIBudgetExceeded):
            _model().invoke("again")


def test_chat_has_its_own_higher_allowance(store: MemStore, monkeypatch) -> None:
    monkeypatch.setenv("AI_TENANT_DAILY_CALLS", "1")
    monkeypatch.setenv("AI_CHAT_DAILY_CALLS", "3")
    llm = _model()
    with ai_budget.for_tenant("t1", "suggestions"):
        llm.invoke("bg")
        with pytest.raises(ai_budget.AIBudgetExceeded):
            llm.invoke("bg2")
    with ai_budget.for_tenant("t1", "chat"):
        for i in range(3):
            llm.invoke(f"chat {i}")
        with pytest.raises(ai_budget.AIBudgetExceeded):
            llm.invoke("chat 4")


def test_a_per_organisation_override_beats_the_default(store: MemStore, monkeypatch) -> None:
    monkeypatch.setenv("AI_TENANT_DAILY_CALLS", "100")
    store.over["t1"] = {"daily_calls": 1}
    with ai_budget.for_tenant("t1", "other"):
        _model().invoke("1")
        with pytest.raises(ai_budget.AIBudgetExceeded):
            _model().invoke("2")


class _Schema(BaseModel):
    answer: str


class _StructuredFake(FakeListChatModel):
    def with_structured_output(self, schema: Any, **_k: Any) -> Any:  # noqa: ANN401
        from langchain_core.runnables import RunnableLambda

        return self | RunnableLambda(lambda m: schema(answer=m.content))


def test_the_structured_wrapper_raises_the_refusal_instead_of_returning_none(store: MemStore, monkeypatch) -> None:
    monkeypatch.setenv("AI_TENANT_DAILY_CALLS", "1")
    store.rows[("t1", ai_budget._today(), "other")] = {"calls": 1, "failed_calls": 0, "input_tokens": 0,
                                                       "output_tokens": 0, "estimated_calls": 0, "est_cost": 0,
                                                       "day": ai_budget._today(), "feature": "other"}
    with ai_budget.for_tenant("t1", "other"), pytest.raises(ai_budget.AIBudgetExceeded):
        llm_invoke.invoke_with_structured_output(_StructuredFake(responses=["a"], callbacks=[ai_budget.GATE]),
                                                 [HumanMessage(content="q")], _Schema)
    with ai_budget.for_tenant("t1", "other"), pytest.raises(ai_budget.AIBudgetExceeded):
        llm_invoke.safe_invoke_text(_model(), "q")


def test_the_structured_wrapper_counts_a_call(store: MemStore) -> None:
    with ai_budget.for_tenant("t1", "suggestions"):
        out = llm_invoke.invoke_with_structured_output(
            _StructuredFake(responses=["yes"], callbacks=[ai_budget.GATE]), [HumanMessage(content="q")], _Schema)
    assert out == _Schema(answer="yes") and store.get("t1", "suggestions")["calls"] == 1


def test_install_turns_a_refusal_into_429_not_500(store: MemStore, monkeypatch) -> None:
    monkeypatch.setenv("AI_TENANT_DAILY_CALLS", "0")
    monkeypatch.setenv("AI_TENANT_DAILY_TOKENS", "1")
    store.rows[("t1", ai_budget._today(), "deck")] = {"calls": 1, "failed_calls": 0, "input_tokens": 5,
                                                      "output_tokens": 0, "estimated_calls": 0, "est_cost": 0,
                                                      "day": ai_budget._today(), "feature": "deck"}
    app = FastAPI()
    ai_budget.install(app)

    @app.get("/x")
    def x() -> dict[str, str]:
        with ai_budget.for_tenant("t1", "deck"):
            return {"a": _model().invoke("q").content}

    r = TestClient(app, raise_server_exceptions=False).get("/x")
    assert r.status_code == 429
    assert r.json()["detail"] == ai_budget.BUDGET_MESSAGE


def test_the_tile_analysis_route_answers_429_with_the_message(store: MemStore, monkeypatch) -> None:
    from auto_ontology.server import tenancy
    from auto_ontology.server.packs import dashboards as D
    from auto_ontology.server.packs import insights

    monkeypatch.setattr(tenancy, "require", lambda request: SimpleNamespace(tenant_id="t1"))
    monkeypatch.setattr(D, "pack_for", lambda tenant: {"filters": []})
    monkeypatch.setattr(D, "filters_from", lambda pack, qp: {})

    def over(*_a: Any, **_k: Any) -> None:
        raise ai_budget.AIBudgetExceeded("t1", "tile_analysis")

    monkeypatch.setattr(insights, "get", over)
    app = FastAPI()
    app.include_router(insights.router, prefix="/api")
    r = TestClient(app).get("/api/packs/dashboards/d/tiles/t/insight")
    assert r.status_code == 429 and r.json()["detail"] == ai_budget.BUDGET_MESSAGE


# ----------------------------------------------------------------------------------------------- caps


def test_the_global_cap_waits_then_reports_busy(store: MemStore, monkeypatch) -> None:
    monkeypatch.setenv("LLM_MAX_INFLIGHT", "2")
    monkeypatch.setenv("AI_TENANT_MAX_INFLIGHT", "0")
    monkeypatch.setenv("AI_BACKGROUND_INFLIGHT_WAIT_S", "0.2")
    a = ai_budget.acquire("t1", "other")
    b = ai_budget.acquire("t2", "other")
    started = time.monotonic()
    with pytest.raises(ai_budget.AIBusy) as err:
        ai_budget.acquire("t3", "other")
    assert 0.15 <= time.monotonic() - started < 2
    assert err.value.status_code == 503 and "busy" in str(err.value)
    ai_budget.release(a, "t1")
    held = ai_budget.acquire("t3", "other")  # a freed slot is usable again
    ai_budget.release(held, "t3")
    ai_budget.release(b, "t2")
    assert ai_budget.in_flight() == {}


def test_one_organisation_cannot_take_every_slot(store: MemStore, monkeypatch) -> None:
    monkeypatch.setenv("LLM_MAX_INFLIGHT", "6")
    monkeypatch.setenv("AI_TENANT_MAX_INFLIGHT", "2")
    monkeypatch.setenv("AI_BACKGROUND_INFLIGHT_WAIT_S", "0.1")
    held = [ai_budget.acquire("greedy", "refresh") for _ in range(2)]
    with pytest.raises(ai_budget.AIBusy):
        ai_budget.acquire("greedy", "refresh")
    other = ai_budget.acquire("polite", "chat")  # another organisation still gets a slot
    assert ai_budget.in_flight() == {"greedy": 2, "polite": 1}
    for h in held:
        ai_budget.release(h, "greedy")
    ai_budget.release(other, "polite")


def test_a_running_model_call_holds_its_slot_and_gives_it_back(store: MemStore, monkeypatch) -> None:
    """End to end through a client: a slow call holds the organisation's only slot, a second one is busy."""
    monkeypatch.setenv("AI_TENANT_MAX_INFLIGHT", "1")
    monkeypatch.setenv("AI_BACKGROUND_INFLIGHT_WAIT_S", "0.2")
    gate = threading.Event()

    class Slow(FakeListChatModel):
        def _call(self, *a: Any, **k: Any) -> str:  # noqa: ANN401
            gate.wait(5)
            return "done"

    slow = Slow(responses=["done"], callbacks=[ai_budget.GATE])
    out: list[str] = []

    def first() -> None:
        with ai_budget.for_tenant("t1", "tile_analysis"):
            out.append(slow.invoke("q").content)

    th = threading.Thread(target=first)
    th.start()
    deadline = time.monotonic() + 5
    while ai_budget.in_flight().get("t1") != 1 and time.monotonic() < deadline:
        time.sleep(0.01)
    with ai_budget.for_tenant("t1", "tile_analysis"), pytest.raises(ai_budget.AIBusy):
        _model().invoke("second")
    gate.set()
    th.join(5)
    assert out == ["done"] and ai_budget.in_flight() == {}
    with ai_budget.for_tenant("t1", "tile_analysis"):
        _model().invoke("third")  # the slot came back
    assert store.get("t1", "tile_analysis")["calls"] == 2


def test_a_failed_call_releases_its_slot_and_is_counted_as_failed(store: MemStore, monkeypatch) -> None:
    monkeypatch.setenv("AI_TENANT_MAX_INFLIGHT", "1")

    class Boom(FakeListChatModel):
        def _call(self, *a: Any, **k: Any) -> str:  # noqa: ANN401
            raise ValueError("bad request")

    with ai_budget.for_tenant("t1", "other"):
        for _ in range(2):
            with pytest.raises(ValueError):
                Boom(responses=["x"], callbacks=[ai_budget.GATE]).invoke("q")
    r = store.get("t1", "other")
    assert r["calls"] == 2 and r["failed_calls"] == 2 and ai_budget.in_flight() == {}


def test_feature_for_keeps_an_enclosing_refresh(store: MemStore) -> None:
    with ai_budget.for_tenant("t1", "refresh"):
        assert ai_budget.feature_for("t1", "tile_analysis") == "refresh"
        with ai_budget.for_tenant("t1", ai_budget.feature_for("t1", "tile_analysis")):
            assert ai_budget.current() == ("t1", "refresh")
    assert ai_budget.feature_for("t1", "tile_analysis") == "tile_analysis"
    assert ai_budget.current() == (ai_budget.UNATTRIBUTED, "other")
    with ai_budget.for_tenant("t1", "nonsense"):
        assert ai_budget.current() == ("t1", "other")


def test_switched_off_the_gate_lets_everything_through(store: MemStore, monkeypatch) -> None:
    monkeypatch.setenv("AI_BUDGET_ENABLED", "0")
    monkeypatch.setenv("AI_TENANT_DAILY_CALLS", "1")
    with ai_budget.for_tenant("t1", "other"):
        for _ in range(3):
            _model().invoke("q")


# ----------------------------------------------------------------------------------------------- admin read


def _admin_app(monkeypatch, admin: bool) -> TestClient:
    from auto_ontology.server import tenancy

    monkeypatch.setattr(tenancy, "require", lambda request: SimpleNamespace(tenant_id="t1"))
    monkeypatch.setattr(tenancy, "is_org_admin", lambda uid, tid: admin and uid == "u-admin" and tid == "t1")
    monkeypatch.setattr(tenancy, "record_denial", lambda *a: None)
    app = FastAPI()
    ai_budget.install(app)
    return TestClient(app)


def test_the_usage_read_is_for_the_organisations_admin_only(store: MemStore, monkeypatch) -> None:
    from auto_ontology.server import tenancy

    r = _admin_app(monkeypatch, admin=False).get("/api/admin/ai-usage", headers={tenancy.USER_HEADER: "u-x"})
    assert r.status_code == 403


def test_the_usage_read_reports_today_seven_days_and_the_limits(store: MemStore, monkeypatch) -> None:
    from auto_ontology.server import tenancy

    monkeypatch.setenv("AI_TENANT_DAILY_CALLS", "50")
    with ai_budget.for_tenant("t1", "tile_analysis"):
        _model().invoke("q")
        _model().invoke("q")
    with ai_budget.for_tenant("t1", "chat"):
        _model().invoke("q")
    with ai_budget.for_tenant("other_org", "chat"):
        _model().invoke("q")
    r = _admin_app(monkeypatch, admin=True).get("/api/admin/ai-usage", headers={tenancy.USER_HEADER: "u-admin"})
    assert r.status_code == 200
    body = r.json()
    assert body["tenant_id"] == "t1"
    today = {f["feature"]: f for f in body["today"]["by_feature"]}
    assert today["tile_analysis"]["calls"] == 2 and today["chat"]["calls"] == 1
    assert body["today"]["total"]["calls"] == 3 and body["last_7_days"]["total"]["calls"] == 3
    assert body["limits"]["background"] == {**body["limits"]["background"], "daily_calls": 50, "used_calls": 2}
    assert body["limits"]["chat"]["used_calls"] == 1
    assert body["limits"]["resets_at"].endswith("T00:00:00+00:00")


# ----------------------------------------------------------------------------------------------- Postgres store


def _pg_or_skip() -> ai_budget.PgStore:
    s = ai_budget.PgStore()
    try:
        s.ensure()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"platform store not reachable: {exc}")
    return s


def test_the_postgres_store_counts_and_reads_back() -> None:
    s = _pg_or_skip()
    tid = f"test_ai_budget_{uuid.uuid4().hex[:10]}"
    day = ai_budget._today()
    try:
        s.record(tid, day, "chat", input_tokens=10, output_tokens=5, estimated=True, failed=False, cost=0.1)
        s.record(tid, day, "chat", input_tokens=1, output_tokens=1, estimated=False, failed=True, cost=0.2)
        s.record(tid, day, "deck", input_tokens=100, output_tokens=0, estimated=False, failed=False, cost=0.0)
        assert s.usage(tid, day, True) == (2, 17)
        assert s.usage(tid, day, False) == (1, 100)
        chat = next(r for r in s.report(tid, day) if r["feature"] == "chat")
        assert (chat["calls"], chat["failed_calls"], chat["estimated_calls"]) == (2, 1, 1)
        assert abs(chat["est_cost"] - 0.3) < 1e-9
        assert s.overrides(tid) == {}
        with s._conn() as c:
            c.execute("INSERT INTO ai_budget (tenant_id, daily_calls) VALUES (%s, 7)", (tid,))
        assert s.overrides(tid) == {"daily_calls": 7}
    finally:
        with s._conn() as c:
            c.execute("DELETE FROM ai_usage WHERE tenant_id=%s", (tid,))
            c.execute("DELETE FROM ai_budget WHERE tenant_id=%s", (tid,))
