"""Harness V3.1 H5 (FF-H5-01): a Chief of Staff answer survives the person leaving the chat, and they are told.

A long run (at least ``LONG_RUN_S``) is announced in the bell before its result is sent — the chat marks that
announcement read when the person sees the answer arrive, so only someone who left finds it unread (the web app's proxy
keeps reading the stream after the browser left, so leaving is not seen by the API). An API client that closes the
stream: the run goes on, its answer is stored, then announced. The announcement opens the original conversation. Waiting for their answer and could not finish
are their own notifications; nothing that was not stored is ever called ready. The notifications are the Work inbox
(the bell): newest first, each with where it opens, unread counted, one or all marked read."""

from __future__ import annotations

import asyncio
import threading
import time
import uuid
from typing import Any

import pytest

from auto_ontology.server.chat import sidekick_chat as sc


async def _leave_after_first_step(gen: Any) -> list[str]:
    got = [await gen.__anext__()]
    await gen.aclose()  # the listener leaves: the stream ends, the run does not
    return got


def _run_that(result: dict[str, Any] | None = None, error: Exception | None = None, delay: float = 0.3) -> Any:
    def run(emit: Any) -> dict[str, Any]:
        emit({"type": "tool_step", "tool": "brain.read", "status": "running"})
        time.sleep(delay)
        if error:
            raise error
        return result or {}

    return run


def _drive(run: Any, persist: Any, away: Any) -> None:
    asyncio.run(_leave_after_first_step(sc._stream(run, persist, away=away)))  # noqa: SLF001


def _wait(box: list[Any], timeout: float = 5.0) -> None:
    end = time.time() + timeout
    while not box and time.time() < end:
        time.sleep(0.05)


ANSWER = {"thread_id": "sk_" + "a" * 32, "answer": "Group EBITDA is 1,483.09 USD m.", "pending": None, "steps": []}


def test_a_listener_that_leaves_still_gets_the_answer_stored_and_announced() -> None:
    stored: list[tuple[str, dict]] = []
    told: list[tuple] = []

    def persist(text: str, info: dict) -> str:
        stored.append((text, info))
        return "m-1"

    _drive(_run_that(ANSWER), persist, lambda mid, res, err: told.append((mid, res, err)))
    _wait(told)
    assert stored == [("Group EBITDA is 1,483.09 USD m.", sc._info(ANSWER))]  # noqa: SLF001 — stored once
    assert told == [("m-1", ANSWER, None)]


def test_the_answer_is_kept_when_the_listener_left_even_without_anyone_to_tell() -> None:
    stored: list[str] = []
    _drive(_run_that(ANSWER), lambda t, i: stored.append(t) or "m-9", None)
    for _ in range(100):
        if stored:
            break
        time.sleep(0.05)
    assert stored == ["Group EBITDA is 1,483.09 USD m."]


def test_a_run_that_fails_after_the_listener_left_is_announced_as_failed() -> None:
    told: list[tuple] = []
    _drive(_run_that(error=RuntimeError("model down")), lambda t, i: "m", lambda *a: told.append(a))
    _wait(told)
    assert told[0][0] is None and told[0][1] is None and isinstance(told[0][2], RuntimeError)


def test_a_long_run_is_announced_before_its_result_is_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sc, "LONG_RUN_S", 0.0)
    order: list[str] = []

    async def all_of(gen: Any) -> None:
        async for f in gen:
            if '"type": "result"' in f:
                order.append("result sent")

    asyncio.run(all_of(sc._stream(_run_that(ANSWER, delay=0), lambda t, i: "m-3",  # noqa: SLF001
                                  away=lambda mid, res, err: order.append(f"announced {mid}"))))
    assert order == ["announced m-3", "result sent"]


def test_a_short_run_that_was_watched_is_not_announced() -> None:
    told: list[tuple] = []

    async def all_of(gen: Any) -> list[str]:
        return [x async for x in gen]

    frames = asyncio.run(all_of(sc._stream(_run_that(ANSWER, delay=0), lambda t, i: "m-2",  # noqa: SLF001
                                           away=lambda *a: told.append(a))))
    assert any('"message_id": "m-2"' in f for f in frames)
    time.sleep(0.3)
    assert told == []


@pytest.fixture
def notified(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    from auto_ontology.harness import identity
    from auto_ontology.server.work import items

    out: list[dict[str, Any]] = []
    monkeypatch.setattr(items, "notify_user", lambda t, r, kind, body, href, dedup: out.append(
        {"tenant": t, "to": r, "kind": kind, "body": body, "href": href, "dedup": dedup}))
    monkeypatch.setattr(identity, "context_for_user", lambda uid, **kw: type("C", (), {"tenant_id": "t1"})())
    return out


def test_ready_waiting_and_failed_open_the_original_conversation(notified: list[dict[str, Any]]) -> None:
    tell = sc._away("u1", "conv-9", "What is the approved forecast for Group EBITDA?")  # noqa: SLF001
    tell("m-1", ANSWER, None)
    waiting = {**ANSWER, "answer": "", "pending": {"kind": "question", "question_id": "q_1", "question": "Which period?"}}
    tell(None, waiting, None)
    tell(None, None, RuntimeError("x"))
    assert [n["kind"] for n in notified] == ["chief_of_staff_ready", "chief_of_staff_waiting", "chief_of_staff_failed"]
    assert all(n["href"] == "/chat?focus=conv-9" and n["to"] == "u1" and n["tenant"] == "t1" for n in notified)
    assert notified[0]["body"] == "Your answer is ready: What is the approved forecast for Group EBITDA?"
    assert notified[1]["body"].endswith("Which period?")


def test_an_answer_that_was_not_stored_is_never_called_ready(notified: list[dict[str, Any]]) -> None:
    sc._away("u1", None, "q")(None, ANSWER, None)  # noqa: SLF001 — no message id: nothing stored
    assert notified == []


# ------------------------------------------------------------------------------------------------- the inbox (Work)


def test_the_inbox_lists_its_own_newest_first_with_where_each_opens_and_counts_unread() -> None:
    from auto_ontology.server.work import items, store

    t, me, other = f"t-h5-{uuid.uuid4().hex[:8]}", "u-me", "u-other"
    with store.tx() as cur:
        items.notify(cur, t, me, "wi-1", "assigned", "A work item for you", f"{t}:1")
    items.notify_user(t, me, "chief_of_staff_ready", "Your answer is ready: X", "/chat?focus=c1", f"{t}:2")
    items.notify_user(t, me, "chief_of_staff_ready", "Your answer is ready: X", "/chat?focus=c1", f"{t}:2")  # once
    items.notify_user(t, other, "chief_of_staff_ready", "Someone else's", "/chat?focus=c2", f"{t}:3")
    mine = items.notifications(t, me)
    assert [n["body"] for n in mine] == ["Your answer is ready: X", "A work item for you"]
    assert [n["href"] for n in mine] == ["/chat?focus=c1", "/work/items/wi-1"]
    assert items.unread(t, me) == 2 and items.unread(t, other) == 1
    store.q("UPDATE work_notification SET read_at=now() WHERE tenant_id=%s AND recipient_id=%s AND id=%s",
            (t, me, mine[0]["id"]))
    assert items.unread(t, me) == 1
    store.q("DELETE FROM work_notification WHERE tenant_id=%s", (t,))


def test_the_route_marks_one_or_all_of_the_persons_own_read(monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    from auto_ontology.server.work import items, router, store

    t = f"t-h5-{uuid.uuid4().hex[:8]}"
    for i in range(3):
        items.notify_user(t, "u-me", "k", f"n{i}", None, f"{t}:{i}")
    items.notify_user(t, "u-other", "k", "theirs", None, f"{t}:x")
    monkeypatch.setattr(router, "_who", lambda request: (t, "u-me"))
    from fastapi import FastAPI

    app = FastAPI()
    app.include_router(router.router, prefix="/api")
    http = TestClient(app)
    body = http.get("/api/work/notifications").json()
    assert body["unread"] == 3 and len(body["notifications"]) == 3
    first = body["notifications"][0]["id"]
    assert http.post(f"/api/work/notifications/read?id={first}").json() == {"ok": True}
    assert http.get("/api/work/notifications").json()["unread"] == 2
    items.notify_user(t, "u-me", "chief_of_staff_ready", "ready", "/chat?focus=c7", f"{t}:c7")
    items.notify_user(t, "u-other", "chief_of_staff_ready", "theirs too", "/chat?focus=c7", f"{t}:c7o")
    http.post("/api/work/notifications/read?href=/chat%3Ffocus%3Dc7")  # the chat saw that answer arrive
    assert http.get("/api/work/notifications").json()["unread"] == 2 and items.unread(t, "u-other") == 2
    http.post("/api/work/notifications/read")
    assert http.get("/api/work/notifications").json()["unread"] == 0
    assert items.unread(t, "u-other") == 2  # someone else's stay unread
    store.q("DELETE FROM work_notification WHERE tenant_id=%s", (t,))


def test_two_answers_storing_at_once_store_one(monkeypatch: pytest.MonkeyPatch) -> None:
    """The stream and the away path may both reach persist; only one stores."""
    stored: list[int] = []
    gate = threading.Event()

    def persist(text: str, info: dict) -> str:
        gate.wait(1)
        stored.append(1)
        return "m"

    told: list[Any] = []
    _drive(_run_that(ANSWER, delay=0.1), persist, lambda *a: (told.append(a), gate.set()))
    gate.set()
    _wait(told)
    assert len(stored) == 1
