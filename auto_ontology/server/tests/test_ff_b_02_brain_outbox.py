"""M7 B-02: the Company Brain outbox, on a throw-away database. An approved record's event is enqueued once per source
version; the projector writes its facts idempotently, checks an independent checksum of the source (stale when it
moved on), retries a failing projection and then marks it failed with the reason, never counts a projection that wrote
nothing as done, and lets an administrator reprocess with a reason (audited). Two drains never project the same event
twice. The sources and the projection itself are stubbed; the outbox table, claims and audit are real."""

from __future__ import annotations

import threading

import pytest

from auto_ontology.server.brain import outbox
from auto_ontology.server.fpa import store
from auto_ontology.server.work.tests.conftest import ORG_A, World, work_db, world  # noqa: F401 — fixtures

SRC: dict[str, tuple[str, str] | None] = {}
CALLS: list[str] = []
CERTIFIED: set[tuple[str, str]] = set()


@pytest.fixture
def ob(world: World, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    SRC.clear()
    CALLS.clear()
    CERTIFIED.clear()
    monkeypatch.setattr(outbox, "_ready", set())
    monkeypatch.setattr(outbox, "SOURCES", {k: (lambda t, ref, cur=None: SRC.get(ref)) for k in outbox.KINDS})

    def project(t: str, kind: str, ref: str) -> int:
        CALLS.append(ref)
        src = SRC.get(ref)
        if src and ref != "writes-nothing":
            CERTIFIED.add((ref, src[0]))
        return 1

    monkeypatch.setattr(outbox, "_project", project)
    monkeypatch.setattr(outbox, "_certified", lambda t, kind, ref, version: (ref, version) in CERTIFIED)
    outbox._ensure()  # noqa: SLF001
    with store.tx() as cur:
        cur.execute("DELETE FROM brain_outbox")


def _enqueue(ref: str, version: str = "v1", checksum: str = "c1") -> bool:
    SRC[ref] = (version, checksum)
    with store.tx() as cur:
        return outbox.enqueue(cur, ORG_A, "variance_case", ref, version, checksum)


def _rows() -> list[dict]:
    return store.q("SELECT * FROM brain_outbox WHERE tenant_id=%s ORDER BY id", (ORG_A,))


def test_one_event_per_source_version_and_an_idempotent_projection(ob: None) -> None:
    assert _enqueue("case-1") and not _enqueue("case-1")  # the same approved version: enqueued once
    assert outbox.drain(ORG_A)["projected"] == 1 and CALLS == ["case-1"]
    assert outbox.drain(ORG_A)["projected"] == 0 and CALLS == ["case-1"]  # nothing pending: nothing projected again
    assert _enqueue("case-1", "v2", "c2")  # a new approved version is a new event
    assert outbox.drain(ORG_A)["projected"] == 1
    assert [r["status"] for r in _rows()] == ["projected", "projected"]


def test_a_source_that_moved_on_is_stale_and_not_projected(ob: None) -> None:
    _enqueue("case-2")
    SRC["case-2"] = ("v1", "changed")  # the figures changed after the event
    assert outbox.drain(ORG_A)["stale"] == 1 and CALLS == []
    SRC["case-3"] = None
    with store.tx() as cur:
        outbox.enqueue(cur, ORG_A, "variance_case", "case-3", "v1", "c1")  # no longer approved
    assert outbox.drain(ORG_A)["stale"] == 1 and CALLS == []


def test_a_failing_projection_is_retried_then_failed_with_its_reason(ob: None, monkeypatch: pytest.MonkeyPatch) -> None:
    _enqueue("case-4")
    monkeypatch.setattr(outbox, "_project", lambda t, k, r: (_ for _ in ()).throw(RuntimeError("Brain down")))
    for _ in range(outbox.MAX_ATTEMPTS - 1):
        assert outbox.drain(ORG_A)["retry"] == 1
    assert outbox.drain(ORG_A)["failed"] == 1
    st = outbox.status(ORG_A)
    assert st["counts"]["variance_case"] == {"failed": 1} and st["failed"][0]["error"] == "Brain down"
    assert outbox.pending(ORG_A, "variance_case", "case-4")  # its facts read as PROJECTION_PENDING


def test_a_projection_that_wrote_nothing_is_not_done(ob: None) -> None:
    _enqueue("writes-nothing")
    assert outbox.drain(ORG_A)["retry"] == 1
    assert _rows()[0]["status"] == "pending" and "wrote no fact" in _rows()[0]["error"]


def test_reprocessing_needs_a_reason_is_audited_and_writes_nothing_twice(ob: None) -> None:
    _enqueue("case-5")
    outbox.drain(ORG_A)
    with pytest.raises(Exception, match="reason"):
        outbox.reprocess(ORG_A, "admin_a", "variance_case", "short")
    with pytest.raises(Exception, match="Unknown kind"):
        outbox.reprocess(ORG_A, "admin_a", "nonsense", "Rebuild after the schema change")
    assert outbox.reprocess(ORG_A, "admin_a", "variance_case", "Rebuild after the schema change") == 1
    assert outbox.drain(ORG_A)["projected"] == 1 and len(CERTIFIED) == 1  # projected again, one fact
    ev = store.q("SELECT * FROM work_event WHERE tenant_id=%s AND event_type='brain_outbox_reprocessed'", (ORG_A,))
    assert ev and ev[-1]["actor_id"] == "admin_a" and ev[-1]["reason"] == "Rebuild after the schema change"


def test_two_drains_never_project_the_same_event_twice(ob: None) -> None:
    for i in range(12):
        _enqueue(f"case-p{i}")
    threads = [threading.Thread(target=outbox.drain, args=(ORG_A,)) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(CALLS) == sorted(f"case-p{i}" for i in range(12))
    assert all(r["status"] == "projected" for r in _rows())


def test_a_superseded_run_is_not_an_error_and_a_failing_event_blocks_nothing(ob: None,
                                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    for ref in ("old-run", "stuck", "case-6"):
        _enqueue(ref)
    real = outbox._project  # noqa: SLF001

    def project(t: str, kind: str, ref: str) -> int:
        if ref == "old-run":
            raise outbox.Superseded(ref)
        if ref == "stuck":
            raise RuntimeError("Brain down")
        return real(t, kind, ref)

    monkeypatch.setattr(outbox, "_project", project)
    out = outbox.drain(ORG_A)
    assert out["superseded"] == 1 and out["retry"] == 1 and out["projected"] == 1  # case-6 behind the stuck one
    assert {r["source_ref"]: r["status"] for r in _rows()} == {"old-run": "superseded", "stuck": "pending",
                                                              "case-6": "projected"}
