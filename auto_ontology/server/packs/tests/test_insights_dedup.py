"""Two people opening the same tile at once write its analysis once: the second waits on the scope's Postgres
advisory lock and reads the row the first stored. Needs the platform store (skipped when it is not reachable); the
dashboard and the model are replaced, and the rows written are removed afterwards."""

from __future__ import annotations

import threading
import time
import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException

from auto_ontology.server.packs import dashboards as D
from auto_ontology.server.packs import insights, library

TILE = {"id": "t1", "key": "t1", "type": "bars", "title": "Oil by field", "rows": [{"label": "North", "value": 1}]}


@pytest.fixture
def tenant() -> Any:
    try:
        insights._ensure()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"platform store not reachable: {exc}")
    t = SimpleNamespace(tenant_id=f"test_dedup_{uuid.uuid4().hex[:10]}", display_name="Test", domain_brief="")
    yield t
    with insights._conn() as c:
        c.execute("DELETE FROM pack_tile_insight WHERE tenant_id=%s", (t.tenant_id,))


@pytest.fixture
def fake_dashboard(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    calls = {"n": 0}

    def slow_generate(*_a: Any, **_k: Any) -> dict[str, Any]:
        calls["n"] += 1
        time.sleep(1.0)
        return {"headline": {"text": f"draft {calls['n']}"}, "findings": [], "actions": [],
                "grounding": {"grounded": True}}

    monkeypatch.setattr(D, "pack_for", lambda tenant: {"filters": [], "dashboards": []})
    monkeypatch.setattr(D, "default_period", lambda pack: "2026-09")
    monkeypatch.setattr(D, "dashboard", lambda *a, **k: {"title": "Fields", "tiles": [TILE]})
    monkeypatch.setattr(D, "tile_values", lambda *a, **k: {})
    monkeypatch.setattr(insights, "_skill", lambda uid: ("", ""))
    monkeypatch.setattr(library, "require_tool", lambda *a: None)
    monkeypatch.setattr(library, "stamp", lambda *a: "s")
    monkeypatch.setattr(insights, "generate", slow_generate)
    return calls


def test_two_concurrent_requests_generate_once(tenant: Any, fake_dashboard: dict[str, Any]) -> None:
    results: list[dict[str, Any]] = []
    errors: list[BaseException] = []

    def open_tile() -> None:
        try:
            results.append(insights.get(tenant, "u", "d1", "t1", None, {}, False))
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=open_tile) for _ in range(2)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(30)
    assert not errors, errors
    assert fake_dashboard["n"] == 1
    assert sorted(r["stored"] for r in results) == [False, True]
    assert results[0]["id"] == results[1]["id"]
    assert {r["headline"]["text"] for r in results} == {"draft 1"}
    with insights._conn() as c:
        assert c.execute("SELECT count(*) AS n FROM pack_tile_insight WHERE tenant_id=%s",
                         (tenant.tenant_id,)).fetchone()["n"] == 1


def test_a_refresh_racing_a_refresh_writes_once(tenant: Any, fake_dashboard: dict[str, Any]) -> None:
    first = insights.get(tenant, "u", "d1", "t1", None, {}, False)
    assert fake_dashboard["n"] == 1
    # the stored row is stale for a refresh when it is not grounded
    with insights._conn() as c:
        c.execute("UPDATE pack_tile_insight SET payload = jsonb_set(payload, '{grounding,grounded}', 'false') "
                  "WHERE id=%s", (first["id"],))
    results: list[dict[str, Any]] = []
    threads = [threading.Thread(target=lambda: results.append(insights.get(tenant, "u", "d1", "t1", None, {}, True)))
               for _ in range(2)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(30)
    assert fake_dashboard["n"] == 2  # one regeneration, not two
    assert len({r["id"] for r in results}) == 1 and results[0]["id"] != first["id"]


def test_a_second_writer_gives_up_with_try_again_after_the_wait(tenant: Any) -> None:
    holding, done = threading.Event(), threading.Event()

    def hold() -> None:
        with insights._single_writer(tenant.tenant_id, "scope-x"):
            holding.set()
            done.wait(10)

    th = threading.Thread(target=hold)
    th.start()
    assert holding.wait(10)
    try:
        started = time.monotonic()
        with pytest.raises(HTTPException) as err, insights._single_writer(tenant.tenant_id, "scope-x", wait_s=0.6):
            pass
        assert err.value.status_code == 503 and err.value.detail == insights.BEING_WRITTEN
        assert time.monotonic() - started >= 0.5
    finally:
        done.set()
        th.join(10)
    with insights._single_writer(tenant.tenant_id, "scope-x", wait_s=1):  # free again once the writer is done
        pass


def test_scope_keys_differ_per_organisation() -> None:
    assert insights._lock_key("a", "s") != insights._lock_key("b", "s")
    assert insights._lock_key("a", "s") == insights._lock_key("a", "s")
