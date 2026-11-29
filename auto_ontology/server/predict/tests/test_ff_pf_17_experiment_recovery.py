"""FF-PF-17 (PF-P2-01): an experiment interrupted by a restart ends as failed and says so; a queued one nobody
claimed is started again; one process runs an experiment once."""

from __future__ import annotations

from typing import Any

import pytest

from auto_ontology.server.predict import pipeline


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    w: dict[str, Any] = {"sql": [], "steps": [], "audit": [], "threads": [], "claimable": True}

    def q(sql: str, args: Any = (), one: bool = False) -> Any:
        s = " ".join(sql.split())
        w["sql"].append(s)
        if s.startswith("UPDATE pi_experiment SET status='failed'") and "WHERE id=%s" in s:
            return {"id": args[1]}  # the run's own failure
        if s.startswith("UPDATE pi_experiment SET status='failed'"):
            assert "coalesce(heartbeat_at, started_at) < now() - interval '5 minutes'" in s
            return [{"id": 4, "tenant_id": "t", "started_by": "u"}]
        if s.startswith("SELECT id FROM pi_experiment WHERE status='queued'"):
            return [{"id": 9}]
        if s.startswith("UPDATE pi_experiment SET status='running'"):
            ok, w["claimable"] = w["claimable"], False
            return {"id": args[1]} if ok else None
        if s.startswith("SELECT * FROM pi_experiment"):
            return {"id": args[0], "spec_id": 1, "tenant_id": "t", "started_by": "u"}
        if s.startswith("SELECT * FROM pi_spec"):
            return {"config": {"horizon_months": 3, "target": {}}}
        raise AssertionError(s)

    class T:
        def __init__(self, target: Any, args: tuple[Any, ...], **_k: Any) -> None:
            w["threads"].append((target.__name__, args))

        def start(self) -> None:
            return None

    monkeypatch.setattr(pipeline.store, "q", q)
    monkeypatch.setattr(pipeline.store, "audit", lambda *a: w["audit"].append(a[2]))
    monkeypatch.setattr(pipeline.store, "settings", lambda _t: {})
    monkeypatch.setattr(pipeline, "_step", lambda *a, **k: w["steps"].append(a[1:3]))
    monkeypatch.setattr(pipeline.threading, "Thread", T)
    monkeypatch.setattr(pipeline.tenancy, "all_tenants", lambda: [type("X", (), {"tenant_id": "t", "catalog_database": "wh"})()])
    return w


def test_a_silent_running_experiment_is_failed_and_a_waiting_one_restarted(fake: dict[str, Any]) -> None:
    assert pipeline.recover() == {"interrupted": 1, "restarted": 1}
    assert fake["steps"] == [("error", "fail")] and fake["audit"] == ["experiment_interrupted"]
    assert fake["threads"] == [("run", (9,))]


def test_an_experiment_is_run_by_one_process_only(fake: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(pipeline.dataset, "check_target", lambda *_a: calls.append("work") or (_ for _ in ()).throw(
        RuntimeError("stop here")))
    pipeline.run(5)  # claims it and starts working (stopped by the fake right away)
    pipeline.run(5)  # a second process: the claim fails, nothing runs
    assert calls == ["work"]
