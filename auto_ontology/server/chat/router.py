# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Chat streaming endpoint — wraps the LangGraph text-to-SQL pipeline.

Each chat request runs in a prewarmed agent subprocess from
``WarmPool``. See ``worker.py`` for why subprocess isolation is
necessary (cancellation of sync, C-blocked agent code) and how the warm
pool keeps the cold-start cost off the request path.

Concurrency model
-----------------
Each conversation gets its own warm agent subprocess and may only have one
in-flight stream at a time; different conversations run fully independently
(each `WarmPool.acquire()` cold-starts a fresh subprocess if no standby is
free, so there's no cap on how many conversations can run concurrently).
Slots are keyed by the authenticated user plus ``conversation_id``. Stateless
calls (no ``conversation_id``, see ``ChatRequest``) get a fresh, unique key
per request instead and so never contend with anything.

* If the conversation's slot is empty → request runs.
* If the slot is held by a stream whose **client is still connected**
  (typical case: a second browser window/tab posting concurrently into the
  same conversation) → the new request is rejected with HTTP 409.
* If the slot is held by an **orphaned** stream (its ASGI client disconnected
  and ``client_alive`` was cleared) → the new request preempts: the orphan
  worker is killed-and-replaced via the pool, and the new request takes the
  standby.

  **Web-app caveat:** the Next.js ``/api/chat/completions`` proxy tees the
  upstream SSE stream and keeps the FastAPI connection alive until the run
  finishes (so ``after()`` can persist the assistant turn). Browser
  navigate-away therefore does **not** free the slot for web-app requests —
  a second submit into the same conversation still gets 409 until the run
  completes. Use ``/chat/watch`` to reattach instead.

Disconnecting never cuts the answer short
------------------------------------------
A disconnected client (navigate-away, switch to another conversation, closed
tab) only clears ``client_alive`` — it does **not** cancel the run. ``_pump``
keeps draining the worker and persisting the result independently of any HTTP
connection, so the agent always finishes and the full answer always lands in
the conversation, whether or not anyone is still watching. The only things
that actually kill an in-flight worker are an explicit ``POST /chat/cancel``
(Stop button) or a genuinely new question preempting an orphaned slot above.
Reattach with ``/chat/watch`` to see a run that kept going after you left.

The chart/table bubble is guaranteed too
-----------------------------------------
Once the SQL answer ("Message 1") lands, ``_pump`` immediately generates and
persists the chart-or-table bubble ("Message 2") itself — see
``_build_charts_event``. It streams back as its own ``charts`` SSE event once
ready, so a still-connected client renders it with no extra request, and
``/chat/watch`` replays it for anyone who reattaches later. Same guarantee as
the SQL answer: it exists whether or not a browser tab is still around to ask
for it — provided the call had a ``conversation_id`` to persist into.
Stateless calls (no ``conversation_id``) don't get a chart step at all, same
as they never got the old client-driven visualize step without an
authenticated conversation to save into.

Disconnect detection
--------------------
A relying-on-write-failure ("the next heartbeat will fail") detection is too
slow in practice — the kernel buffers small writes and disconnect-triggered
GeneratorExit only fires when the response object is garbage-collected,
which can be tens of seconds. We instead spawn a per-request async watchdog
that polls ASGI ``http.disconnect`` and clears ``client_alive`` within one
poll interval (~100 ms), freeing the slot for any follow-up request.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Generator
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response, StreamingResponse

from auto_ontology.dal import datasources as datasources_dal
from auto_ontology.dal.terms import semantic_layer_calculated
from auto_ontology.retrieval.text_to_sql.visualization import analyze_and_visualize
from auto_ontology.server.chat.helpers import (
    NODE_LABELS,
    ChatRequest,
    build_result_message,
)
from auto_ontology.server.chat.conversation_dal import (
    ConversationAccessError,
    create_stateless_analytics,
    persist_analytics_result,
    persist_assistant_result,
    persist_result_message,
    prepare_conversation,
)
from auto_ontology.server.chat import definitions as chat_definitions
from auto_ontology.server.chat import documents as chat_documents
from auto_ontology.server.chat import general as chat_general
from auto_ontology.server.chat import outcome as chat_outcome
from auto_ontology.server.chat import sidekick_chat as chat_sidekick
from auto_ontology.server.chat import answer_check as chat_answer_check
from auto_ontology.server.chat import sql_turn as chat_sql
from auto_ontology.server.chat import tools as chat_tools
from auto_ontology.server.chat import export as chat_export
from auto_ontology.server.chat import periods as chat_periods
from auto_ontology.server.chat.settings_dal import is_visualization_enabled
from auto_ontology.server.chat.worker import PrewarmedWorker, get_pool
from auto_ontology.server.identity import resolve_internal_user
from auto_ontology.utils.llm_invoke import get_llm_client, get_non_reasoning_llm_client
from auto_ontology.server.responses import ChatCancelResponse

logger = logging.getLogger(__name__)

router = APIRouter()


class EventStreamResponse(StreamingResponse):
    """Declares the SSE media type so the spec doesn't also claim JSON."""

    media_type = "text/event-stream"


# The two streaming routes emit OpenAI-style SSE frames rather than a JSON
# body, so they document a media type instead of a response_model.
SSE_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {
        "content": {"text/event-stream": {"schema": {"type": "string"}}},
        "description": "Server-sent events; the stream ends with `data: [DONE]`",
    }
}

# Built once at import time, same fallback order as the main agent pipeline
# (auto_ontology.retrieval.text_to_sql.main): prefer the cheaper non-reasoning model,
# fall back to the main reasoning model. Neither client does I/O at
# construction time, so this is safe to build eagerly; a missing API key
# just leaves the client as ``None`` and ``_build_charts_event`` soft-fails
# per run.
try:
    _non_reasoning_llm = get_non_reasoning_llm_client(max_tokens=2048)
except (ValueError, EnvironmentError) as e:
    logger.warning("Chart generation: failed to init non-reasoning LLM: %s", e)
    _non_reasoning_llm = None

try:
    _reasoning_llm = get_llm_client()
except (ValueError, EnvironmentError) as e:
    logger.warning("Chart generation: failed to init reasoning LLM: %s", e)
    _reasoning_llm = None

# Returned as the 409 detail when a chat is attempted before the semantic
# layer has been built.
_SEMANTIC_MISSING_MSG = (
    "The semantic layer hasn't been created yet, so I can't answer questions. "
    "Enable semantic compilation to build it."
)

# How often the watchdog polls the ASGI disconnect signal. Small enough that
# a navigate-away → come-back-and-ask flow always finds the slot free.
_DISCONNECT_POLL_S = 0.1

# How often `_stream_slot` re-checks `slot.buffer` for new events when it
# has caught up to the live tail. Also the SSE heartbeat cadence.
_BUFFER_POLL_S = 0.25

# Headers every SSE response here carries. Shared so the two endpoints cannot
# drift apart — ``/chat/watch`` is a GET, so it is the one a shared cache would
# actually be willing to store.
#
# ``no-store``, not ``no-cache``: the latter permits storing the response and
# only requires revalidation before reuse, and these bodies carry the user's
# SQL and the rows it returned. ``X-Accel-Buffering`` is what stops nginx from
# buffering the stream; the cache directive has no bearing on that.
_SSE_HEADERS = {
    "Cache-Control": "no-store",
    "X-Accel-Buffering": "no",
}


def _resolve_chat_target_db(target_db: str | None) -> str | None:
    """Resolve a catalog database UUID or name to its canonical name."""
    if target_db is None or not target_db.strip():
        return None

    requested = target_db.strip()
    databases = datasources_dal.fetch_databases(zone_ids=None)
    for database in databases:
        database_id = str(database.get("id") or "").strip()
        database_name = str(database.get("name") or "").strip()
        if database_name and (
            requested == database_id or requested.casefold() == database_name.casefold()
        ):
            return database_name

    raise HTTPException(
        status_code=422,
        detail=(
            f"target_db {target_db!r} does not match a catalog database UUID or name."
        ),
    )


@dataclass
class _Slot:
    """In-flight stream descriptor stored in ``_active_slots``."""

    key: str
    worker: PrewarmedWorker
    user_id: str | None
    conversation_id: UUID | None
    analytics_id: str | None
    # The question this run answers — needed by ``_pump`` to generate the
    # chart step itself (mirrors what the client used to pass to
    # ``POST /chat/visualize``).
    question: str
    client_alive: threading.Event
    # Set if the watchdog detected a client disconnect. Tells the stream's
    # finally whether to ``replace`` the worker (cancel) or ``return_alive``
    # it to the warm pool (natural completion).
    cancelled: threading.Event
    # Latches the moment any path (watchdog or pump) has called back into
    # the pool, so the second path doesn't double-release.
    released: threading.Event
    # Append-only log of every SSE event this run has produced so far,
    # filled by ``_pump`` independently of any HTTP connection. Any number
    # of ``_stream_slot`` consumers (the original submitter, plus any
    # ``/chat/watch`` reconnects) replay it from index 0 and then keep
    # tailing it live — this is what lets a reloaded browser tab resume
    # watching a run that started before the reload.
    buffer: list[dict] = field(default_factory=list)
    buffer_lock: threading.Lock = field(default_factory=threading.Lock)
    # ADR-14: the gateway turn of this data question; every query the agent runs is written to its call log
    ledger: Any = None
    # ADR-20: the language of the "Tools used" line added to the agent's answer ("" = none)
    tools_lang: str = ""
    # Set once the worker's event generator ends (naturally or via error),
    # i.e. once ``buffer`` is complete and no more events will ever be
    # appended.
    finished: threading.Event = field(default_factory=threading.Event)
    # Last SQL the run streamed out (from a ``sql`` event). A failure after
    # the query was validated — execution errors that exhaust the retry
    # budget, or a hard error — produces an answer with no ``sql_code``, so
    # without remembering it here the query the user just watched fail would
    # vanish from the persisted turn the moment the page reloaded. A run that
    # never got a query past validation has no ``sql`` event and so persists
    # none. See ``_pump``.
    last_sql: str | None = None
    # The organisation's data as-of date (the dashboards' last day with data); relative periods were resolved
    # against it and an all-zero answer from a window after it is not shown as real zeros
    asof: date | None = None
    # The line that opens the answer: the period the question's "last week" etc. resolved to
    period_note: str = ""
    # "create a deck on ...": the answer gets a link to its PowerPoint deck (ADR-17 deck engine)
    deck: bool = False
    deck_fmt: str = "pptx"


# Keyed by authenticated user + conversation_id (or a per-request unique key
# for stateless calls), so distinct users and conversations never contend.
_active_slots: dict[str, _Slot] = {}
_slot_lock = threading.Lock()


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


def _try_claim_slot(new_slot: _Slot) -> _Slot | None:
    """Install ``new_slot`` under its key if the previous holder is gone.

    Returns the displaced slot (caller must replace its worker via the pool)
    on success. Raises HTTPException(409) if the previous slot for this key
    still has a live client.
    """

    with _slot_lock:
        prev = _active_slots.get(new_slot.key)
        if prev is not None and prev.client_alive.is_set():
            raise HTTPException(
                status_code=409,
                detail="Conversation in progress",
            )
        _active_slots[new_slot.key] = new_slot
        return prev


def _release(slot: _Slot) -> None:
    """Free the slot and hand the worker back to the pool.

    Idempotent. ``slot.cancelled`` decides whether the worker is killed
    (cancel) or returned alive (natural end). The first caller wins; the
    second is a no-op via ``slot.released``.
    """

    if slot.released.is_set():
        return
    slot.released.set()
    slot.client_alive.clear()

    with _slot_lock:
        if _active_slots.get(slot.key) is slot:
            del _active_slots[slot.key]

    pool = get_pool()
    if slot.cancelled.is_set():
        pool.replace(slot.worker)
    else:
        pool.return_alive(slot.worker)


async def _watch_disconnect(http_request: Request, slot: _Slot) -> None:
    """Mark the slot orphaned the moment the ASGI client disconnects.

    Without this, the sync streaming generator only learns the client is
    gone when its next write to the socket fails — and the kernel happily
    buffers small heartbeat writes, so that signal can lag by tens of
    seconds, holding the slot and forcing follow-up requests into 409.

    Crucially, this only clears ``client_alive`` — it never cancels the
    run or releases the slot itself. A disconnected client (navigated
    away, switched to another conversation, closed the tab) must not cut
    the agent off mid-answer: ``_pump`` keeps draining the worker and
    persisting the result regardless of whether anyone is watching, so the
    run always finishes and the full answer always lands in the
    conversation. Clearing ``client_alive`` only makes the slot eligible
    for preemption — i.e. a genuinely new question posted into the same
    conversation (see ``_try_claim_slot``) is what actually cancels an
    orphaned run, not the mere act of disconnecting.
    """

    while slot.client_alive.is_set():
        try:
            disconnected = await http_request.is_disconnected()
        except Exception:  # noqa: BLE001 — defensive; never want to leak
            logger.exception("Disconnect watchdog failed")
            return
        if disconnected:
            slot.client_alive.clear()
            return
        await asyncio.sleep(_DISCONNECT_POLL_S)


def _build_charts_event(slot: _Slot, answer: dict[str, Any]) -> dict[str, Any] | None:
    """Compute and persist Message 2 (chart, or the raw result table) for ``answer``.

    Runs unconditionally from ``_pump`` — the same guarantee the SQL answer
    already gets — instead of depending on a browser tab staying around to
    ask for it. Returns the SSE event to buffer (so any live/reattached
    consumer renders it immediately), or ``None`` when there's nothing to
    show (no executed result).
    """

    # Stateless calls (no ``conversation_id``) have nowhere to persist a
    # chart bubble to, so they simply don't get one.
    if slot.conversation_id is None or slot.user_id is None:
        return None

    sql_response_from_db = answer.get("sql_response_from_db")
    if not sql_response_from_db:
        return None

    charts: list[dict[str, Any]] | None = None
    llm = _non_reasoning_llm or _reasoning_llm
    if llm is not None:
        try:
            if is_visualization_enabled():
                charts = analyze_and_visualize(
                    llm=llm,
                    question=slot.question,
                    sql=str(answer.get("sql_code") or ""),
                    sql_response_from_db=sql_response_from_db,
                )
        except Exception:  # noqa: BLE001 — charts are best-effort
            logger.exception("Chart generation failed")

    if slot.cancelled.is_set():
        return None

    built = build_result_message(sql_response_from_db, charts)
    if built is None:
        return None
    content, sql_response = built

    if slot.cancelled.is_set():
        return None

    try:
        persist_result_message(
            conversation_id=slot.conversation_id,
            user_id=slot.user_id,
            content=content,
            sql_response=sql_response,
        )
    except Exception:  # noqa: BLE001 — persistence must not break SSE
        logger.exception("Failed to persist chart/result message")

    return {"type": "charts", "content": content, "sql_response": sql_response}


def _pump(slot: _Slot) -> None:
    """Drain ``slot.worker``'s event queue into ``slot.buffer``.

    Runs in its own thread, independent of any HTTP request/response — this
    decoupling is what lets a reloaded/reopened browser tab "reconnect" via
    ``/chat/watch`` and see every step of a run from the start, not just
    whatever happens to arrive after it joins. Releases the slot back to
    the pool once the run ends, naturally or via error, regardless of
    whether anyone is currently watching.
    """

    persisted = False

    def persist_event(event: dict) -> None:
        nonlocal persisted
        if persisted or slot.user_id is None or slot.analytics_id is None:
            return

        event_type = event.get("type")
        if event_type == "result":
            answer = event.get("answer") or {}
            response = str(answer.get("response") or "")
            # An answer the agent gave up on (``unconstructable_sql_response``)
            # carries no SQL, even when a query did run earlier in the turn.
            # Fall back to the last one streamed so the failed query is still
            # in history, matching what the user watched live.
            sql_code = answer.get("sql_code") or slot.last_sql
        elif event_type == "error":
            response = str(event.get("message") or "")
            sql_code = slot.last_sql
        else:
            return
        if not response and not sql_code:
            return

        try:
            if slot.conversation_id is not None:
                persist_assistant_result(
                    conversation_id=slot.conversation_id,
                    user_id=slot.user_id,
                    analytics_id=slot.analytics_id,
                    response=response,
                    sql_code=sql_code,
                )
            else:
                persist_analytics_result(
                    analytics_id=slot.analytics_id,
                    user_id=slot.user_id,
                    response=response,
                    sql_code=sql_code,
                )
            persisted = True
        except Exception:  # noqa: BLE001 — persistence must not break SSE
            logger.exception("Failed to persist assistant conversation turn")

    try:
        for item in slot.worker.events():
            if item is None:
                # Just a queue-poll heartbeat from the worker side; the
                # heartbeat clients actually see is generated per-consumer
                # in `_stream_slot` instead, so there's nothing to buffer.
                continue
            event = item
            if event.get("type") == "step":
                node_name = event.get("node", "")
                event = {**event, "label": NODE_LABELS.get(node_name, node_name)}
            elif event.get("type") == "sql":
                # Streamed straight through for the live view; remembered so
                # the failure paths above have something to persist.
                slot.last_sql = str(event.get("sql") or "") or None
                if slot.ledger is not None and slot.last_sql:
                    slot.ledger.record(slot.last_sql)
            if event.get("type") == "result":
                event = {**event, "answer": _finish_answer(slot, dict(event.get("answer") or {}))}
            persist_event(event)
            with slot.buffer_lock:
                slot.buffer.append(event)
            if event.get("type") == "result" and not slot.cancelled.is_set():
                try:
                    charts_event = _build_charts_event(slot, event.get("answer") or {})
                except Exception:  # noqa: BLE001 — the chart step must not break the run
                    logger.exception("Chart step failed")
                    charts_event = None
                if charts_event is not None:
                    with slot.buffer_lock:
                        slot.buffer.append(charts_event)
    except RuntimeError as exc:
        logger.exception("Agent stream failed")
        error_event = {"type": "error", "message": f"Agent stream failed: {exc}"}
        persist_event(error_event)
        with slot.buffer_lock:
            slot.buffer.append(error_event)
    finally:
        if slot.ledger is not None:
            slot.ledger.close()
        slot.finished.set()
        _release(slot)


def _finish_answer(slot: _Slot, ans: dict[str, Any]) -> dict[str, Any]:
    """The agent's answer as the chat shows it: the period it used on top, never zeros from after the data, the deck
    link when one was asked for, and the "Tools used" line."""
    lang = slot.tools_lang or "en"
    ran = bool(slot.last_sql or ans.get("sql_code"))
    sql = str(ans.get("sql_code") or slot.last_sql or "")
    after = ran and chat_periods.window_after_data(sql, ans.get("sql_response_from_db"), slot.asof)
    if after:
        assert slot.asof is not None
        # zeros from a window after the last data date are not real: say where the data ends, show no zero tiles
        ans["response"] = chat_periods.after_data_answer(slot.asof, lang)
        ans["sql_response_from_db"] = None
    elif slot.period_note and ran:
        ans["response"] = f"{slot.period_note}\n\n{ans.get('response') or ''}"
    check = _answer_check(slot, ans) if ran and not after else None
    used = ["data"]
    extra = ""
    if slot.deck:
        if ran and not after and (ans.get("response") or "").strip() and slot.conversation_id and slot.user_id:
            try:
                turn: int | None = chat_export.question_count(slot.conversation_id, slot.user_id)
            except Exception:  # noqa: BLE001 — the link then holds the whole conversation
                logger.warning("deck: question number unreadable", exc_info=True)
                turn = None
            extra = chat_export.deck_reply(slot.conversation_id, turn or 0, lang, slot.deck_fmt)  # type: ignore[arg-type]
            used.append("export")
        else:
            extra = chat_export.TEXT[lang]["deck_none"]
    if extra:
        ans["response"] = f"{ans.get('response') or ''}\n\n{extra}"
    if slot.tools_lang:
        line = chat_tools.label(used, slot.tools_lang)
        if not ran:
            line += (
                " (catalogue only, no query ran)"
                if slot.tools_lang == "en"
                else " (alleen de catalogus, er liep geen query)"
            )
        ans["response"] = f"{ans.get('response') or ''}\n\n{line}"
    if check:
        ans["response"] = chat_answer_check.attach(ans["response"], check)
        ans["check"] = check
    return ans


def _answer_check(slot: _Slot, ans: dict[str, Any]) -> dict[str, Any] | None:
    """Which figures of the answer were checked against the data (spec 1.3), in the person's own chat turn."""
    ledger = slot.ledger
    if ledger is None or getattr(ledger, "turn", None) is None or not slot.user_id:
        return None
    try:
        from auto_ontology.retrieval.text_to_sql.answer_from_rows import rows_of  # noqa: PLC0415
        from auto_ontology.server import tenancy  # noqa: PLC0415

        tenant = tenancy.for_user(slot.user_id)
        if tenant is None:
            return None
        return chat_answer_check.build(
            tenant=tenant, gw=ledger.gw, turn=ledger.turn, question=slot.question,
            answer=str(ans.get("response") or ""), sql=str(ans.get("sql_code") or slot.last_sql or ""),
            rows=rows_of(ans.get("sql_response_from_db")),
        )
    except Exception:  # noqa: BLE001 — no label is shown rather than a wrong one
        logger.warning("answer check failed", exc_info=True)
        return None


def _subject_token(http_request: Request) -> str | None:
    """Return the caller's SSO JWT when a connection authenticates as the user.

    The frontend forwards the browser user's SSO token (or a service caller's
    own bearer token) as ``Authorization: Bearer``. Fail closed: when any
    connection has "Authenticate as signed-in user" enabled, a request without a
    token is rejected rather than allowed to run under that connection's PAT.
    """
    from auto_ontology.connectors.databricks_oauth import (
        any_connection_uses_sso_federation,
    )

    if not any_connection_uses_sso_federation():
        return None

    header = http_request.headers.get("authorization") or ""
    scheme, _, token = header.partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(
            status_code=401,
            detail=(
                "A connection is configured to authenticate as the signed-in "
                "user, but the request carried no SSO bearer token."
            ),
        )
    return token


def _stream_slot(slot: _Slot) -> Generator[str, None, None]:
    """Replay ``slot.buffer`` from the start, then tail it live.

    Shared by the submitting request and any later ``/chat/watch``
    reconnects — every consumer just reads the same growing buffer, so a
    client that reconnects mid-run sees every step from the beginning
    before catching up to the live tail.
    """

    index = 0
    while True:
        with slot.buffer_lock:
            new_events = slot.buffer[index:]
            index = len(slot.buffer)
        for event in new_events:
            yield _sse(event)
        if new_events:
            continue
        if slot.finished.is_set():
            break
        # SSE comment — keeps the connection alive against any intermediary
        # (proxy/load balancer) that drops idle streams. Clients ignore
        # non-"data:" lines.
        yield ": ping\n\n"
        time.sleep(_BUFFER_POLL_S)

    yield "data: [DONE]\n\n"


async def _export_reply(
    request: ChatRequest, http_request: Request, fmt: str
) -> StreamingResponse:
    """Persist the export request and a reply with the download link, streamed like any answer."""
    return await _direct_reply(request, http_request, None, export_fmt=fmt)


async def _direct_reply(
    request: ChatRequest,
    http_request: Request,
    text: str | None,
    *,
    export_fmt: str | None = None,
) -> StreamingResponse:
    """Persist the user's message and a reply the server wrote without the agent, streamed like any answer."""
    if request.conversation_id is None:  # a stateless question: nothing to persist
        assert text is not None
        return StreamingResponse(
            iter(
                [
                    _sse({"type": "result", "answer": {"response": text}}),
                    "data: [DONE]\n\n",
                ]
            ),
            media_type="text/event-stream",
            headers=_SSE_HEADERS,
        )
    user_id = resolve_internal_user(http_request, required=True)
    assert user_id is not None
    try:
        prepared = await asyncio.to_thread(
            prepare_conversation,
            conversation_id=request.conversation_id,
            user_id=user_id,
            question=request.question,
            source=http_request.headers.get("x-auto-ontology-source") or "api",
        )
    except ConversationAccessError as exc:
        raise HTTPException(status_code=404, detail="Conversation not found") from exc
    if export_fmt is not None:
        counts = await asyncio.to_thread(
            chat_export.summary, request.conversation_id, user_id
        )
        lang = chat_export.language(request.question)
        text = (
            chat_export.reply(request.conversation_id, export_fmt, counts, lang)
            + "\n\n"
            + chat_tools.label(["export"], lang)
        )
    assert text is not None
    try:
        await asyncio.to_thread(
            persist_assistant_result,
            conversation_id=request.conversation_id,
            user_id=user_id,
            analytics_id=prepared.analytics_id,
            response=text,
            sql_code=None,
        )
    except Exception:  # noqa: BLE001 — persistence must not break SSE
        logger.exception("Failed to persist the direct reply")
    frames = [
        _sse({"type": "result", "answer": {"response": text}}),
        "data: [DONE]\n\n",
    ]
    return StreamingResponse(
        iter(frames), media_type="text/event-stream", headers=_SSE_HEADERS
    )


@router.get("/chat/export")
async def chat_export_file(
    conversation_id: UUID,
    format: str,
    request: Request,
    lang: str = "en",
    turn: int | None = None,
) -> Response:
    """The conversation's answered turns as a PDF, Word or PowerPoint file (only for its owner); *turn* gives one
    question and its answer (the deck a "create a deck on ..." message asked for)."""
    if format not in chat_export.MEDIA:
        raise HTTPException(status_code=422, detail="format must be pdf, docx or pptx")
    user_id = resolve_internal_user(request, required=True)
    assert user_id is not None
    try:
        data, name = await asyncio.to_thread(
            chat_export.build, conversation_id, user_id, format, lang, turn or None
        )
    except ConversationAccessError as exc:
        raise HTTPException(status_code=404, detail="Conversation not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    # kept with a task for the person, and on Spaces → Exports (owner, 19 Nov 2026)
    from auto_ontology.server import exports, tenancy  # noqa: PLC0415

    tenant = await asyncio.to_thread(tenancy.for_user, user_id)
    kept = (
        await asyncio.to_thread(
            exports.record, tenant.tenant_id, user_id,
            title=name.rsplit(".", 1)[0], fmt=format, source="chat", body=data,
        )
        if tenant
        else None
    )
    return Response(
        content=data,
        media_type=chat_export.MEDIA[format],
        headers={"Content-Disposition": f'attachment; filename="{name}"', **exports.recorded_headers(kept)},
    )


def _metric_rule(user_id: str | None, question: str) -> str:
    """The approved definitions of the registered metrics the question names (empty when none, or unreadable)."""
    if not user_id:
        return ""
    try:
        from auto_ontology.server import tenancy  # noqa: PLC0415
        from auto_ontology.server.metrics import registry as metric_registry  # noqa: PLC0415

        tenant = tenancy.for_user(user_id)
        return metric_registry.chat_rule(metric_registry.for_tenant(tenant), question) if tenant else ""
    except Exception:  # noqa: BLE001 — the chat answers without the rule rather than not at all
        logger.warning("chat: metric definitions unreadable", exc_info=True)
        return ""


@router.post(
    "/chat/completions",
    response_class=EventStreamResponse,
    responses=SSE_RESPONSES,
)
async def chat_completions(
    request: ChatRequest, http_request: Request
) -> StreamingResponse:
    """Run the text-to-SQL agent and stream OpenAI-style SSE frames back.

    Emits a ``sql`` event once the agent has a validated query, just before it
    executes, so callers can show the SQL while it runs. Emits the final SQL
    and formatted answer as a ``result`` event, then — if that
    answer has an executed result — generates and persists the chart/table
    bubble itself and streams it back as a ``charts`` event before the stream
    closes with ``[DONE]``. Callers that only care about the text/SQL answer
    can still stop reading after ``result``; the chart step and its
    persistence happen server-side regardless of whether anyone keeps
    listening (see ``_build_charts_event``).

    Requires a compiled semantic layer; without one the request is rejected with
    409 rather than run against a bare schema. ``conversation_id`` persists the
    turn and claims that conversation's single run slot — a second concurrent
    request for the same conversation gets 409 too. Omitting ``conversation_id``
    runs the question statelessly: no history, no persisted turn, and no chart
    step (``_build_charts_event`` needs a conversation to save into).
    """
    logger.info("Chat completions request: %s", request.model_dump())

    # The tools this message may use (ADR-20): the composer's selection for this message, else the person's saved
    # choice, else Auto. Validated here: an unknown tool is a 422, one this person may not use now a 403.
    asker = resolve_internal_user(http_request, required=False)
    lang = chat_export.language(request.question)
    chosen = (
        request.tools
        if request.tools is not None
        else await asyncio.to_thread(chat_tools.saved, asker)
    )
    chosen = await asyncio.to_thread(chat_tools.check, asker, list(chosen or []))
    allow = set(chosen) if chosen else set(chat_tools.IDS)

    # ADR-21: the Sidekick answers when the server and the organisation switch it on (its own tools and Admin settings)
    if await asyncio.to_thread(chat_sidekick.enabled_for, asker):
        try:
            return await asyncio.to_thread(
                chat_sidekick.reply, request.question, request.conversation_id, asker, lang,
                http_request.headers.get("x-auto-ontology-source") or "api", request.evidence,
            )
        except ConversationAccessError as exc:
            raise HTTPException(status_code=404, detail="Conversation not found") from exc

    def footer(used: list[str]) -> str:
        return "\n\n" + chat_tools.label(used, lang)

    # "Create a deck on last week's numbers": the data question is answered first (the person's own question, ADR-14),
    # then its answer becomes a PowerPoint deck through the chat export's deck engine (ADR-17). The deck needs the
    # Export tool (composer) and the PowerPoint tool (Admin → Tools); without them the chat says so.
    deck_topic = (
        chat_export.deck_request(request.question)
        if request.conversation_id is not None
        else None
    )
    deck_fmt = chat_export.request_format(request.question) if deck_topic else "pptx"
    if deck_topic:
        # the PowerPoint switch (Admin → Tools) only governs decks; a PDF / Word report needs the Export tool only
        by_admin = deck_fmt == "pptx" and not await asyncio.to_thread(chat_tools.powerpoint_allowed, asker)
        if by_admin or "export" not in allow:
            return await _direct_reply(
                request,
                http_request,
                chat_export.deck_refusal(deck_topic, lang, by_admin=by_admin) + footer([]),
            )
    data_question = deck_topic or request.question

    # "Export this as PDF / Word / PowerPoint": answered with a download link, no model and no SQL (ADR-14)
    export_fmt = (
        chat_export.export_format(request.question)
        if request.conversation_id is not None and not deck_topic
        else None
    )
    if export_fmt:
        if "export" not in allow:
            note = (
                "Export is not among the tools you chose for this chat. Choose Export, or Auto, in Tools."
                if lang == "en"
                else "Exporteren staat niet bij de tools die je voor deze chat koos. Kies Exporteren, of Auto, bij Tools."
            )
            return await _direct_reply(request, http_request, note + footer([]))
        return await _export_reply(request, http_request, export_fmt)

    # ADR-14 (product owner): SQL only for the person's own chat question about the data. Decided here, in code,
    # before any model runs; a message that is not about the data never reaches the SQL agent.
    if chosen and "data" in allow and not (allow & {"documents", "definitions"}):
        # the person chose Data (alone) for this message: their explicit mark that it is about the data
        decision = chat_sql.Decision(True, "explicit", "the person chose the Data tool")
    else:
        previous_sql = await asyncio.to_thread(
            chat_sql.previous_answer_used_sql, request.conversation_id, asker
        )
        from auto_ontology.harness import vocabulary as _vocabulary  # noqa: PLC0415

        # spec 1.1: decided from the organisation's own vocabulary (its metrics, terms, tables and dimension values)
        vocab = await asyncio.to_thread(_vocabulary.for_user, asker)
        decision = chat_sql.decide(
            data_question,
            prediction=request.prediction,
            previous_used_sql=previous_sql,
            vocabulary=vocab,
        )
        if decision.sql_allowed and "data" not in allow:
            decision = chat_sql.Decision(
                False, "none", "Data is not among the chosen tools"
            )
    if decision.sql_allowed:
        # the Admin → Tools switch wins, in Auto too
        avail = {
            a["id"]: a
            for a in await asyncio.to_thread(chat_tools.availability, asker, lang)
        }
        if asker and not avail["data"]["available"]:
            return await _direct_reply(
                request,
                http_request,
                f"{avail['data']['title']}: {avail['data']['reason']}" + footer([]),
            )
    if deck_topic and not decision.sql_allowed:
        # a deck about something that is not a question about the data: the conversation's own export, as before
        fmt = chat_export.export_format(request.question)
        if fmt:
            return await _export_reply(request, http_request, fmt)
    # Relative periods ("last week", "this quarter", "YTD") mean the latest periods of the organisation's data, not of
    # today's calendar: resolved here, in code, against the dashboards' as-of date
    asof = (
        await asyncio.to_thread(chat_periods.asof_for, asker)
        if decision.sql_allowed
        else None
    )
    named = chat_periods.explicit_after(data_question, asof)
    if named is not None and asof is not None:
        return await _direct_reply(
            request,
            http_request,
            chat_periods.after_data_reply(named[0], named[1], asof, lang) + footer([]),
        )
    period = chat_periods.resolve(data_question, asof)
    evidence = request.evidence
    if period is not None and asof is not None:
        rule = chat_periods.evidence(period, asof)
        evidence = f"{rule}\n\n{evidence}" if evidence else rule
    if decision.sql_allowed:
        # the registered definitions of the metrics the question names, in the warehouse's own SQL (spec 1.2): the
        # chat computes a registered figure the way the registry does, signs and filters included
        metric_rule = await asyncio.to_thread(_metric_rule, asker, data_question)
        if metric_rule:
            evidence = f"{metric_rule}\n\n{evidence}" if evidence else metric_rule
    logger.info(
        "Chat turn: sql_allowed=%s basis=%s (%s) tools=%s",
        decision.sql_allowed,
        decision.basis,
        decision.reason,
        sorted(allow) if chosen else "auto",
    )
    if request.target_db and request.target_db.strip():
        # A named database is checked before any answer path, also when the question needs no data: another
        # organisation's database is refused (403, recorded), never silently ignored (fail closed).
        from auto_ontology.server import tenancy as _tenancy_check  # noqa: PLC0415

        await asyncio.to_thread(
            _tenancy_check.tenant_database,
            http_request.headers.get(_tenancy_check.USER_HEADER),
            await asyncio.to_thread(_resolve_chat_target_db, request.target_db),
        )
    if not decision.sql_allowed:
        # Documents first (spec P2b, RAG flag): quoted passages with their sources; otherwise a plain answer with
        # no data access (who the Chief of Staff is, how the app works, what it cannot do)
        async def docs() -> chat_outcome.ToolOutcome:
            return await asyncio.to_thread(
                chat_documents.document_answer,
                asker,
                request.question,
                request.conversation_id,
            )

        async def defs() -> chat_outcome.ToolOutcome:
            return await asyncio.to_thread(
                chat_definitions.definition_answer, asker, request.question
            )

        # a question that names a document goes to the documents first; "what is <measure>" to the definitions
        # first; only the chosen tools
        order = (
            (("documents", docs), ("definitions", defs))
            if decision.reason == "about a document"
            else (("definitions", defs), ("documents", docs))
        )
        # spec 2.1: each tool gives a typed outcome; only the tools that ran are listed, a failure is never told as
        # "nothing covers this"
        text, used, ran, outcomes = None, [], [], {}
        for tool_id, source in order:
            if tool_id not in allow:
                continue
            got = chat_outcome.of(await source())
            outcomes[tool_id] = got
            if got.ran:
                ran.append(tool_id)
            if got.kind == "found":
                text, used = got.text, [tool_id]
                break
        if text:
            return await _direct_reply(request, http_request, text + footer(used))
        docs_failed = outcomes.get("documents", chat_outcome.off("")).kind == "failed"
        if decision.reason == "Data is not among the chosen tools":
            # a question about the data, but the person chose tools without Data: say so, do not guess
            text = (
                "This question needs your organisation's data, and Data is not among the tools you chose. "
                "Choose Data (or Auto) in Tools and ask again."
                if lang == "en"
                else "Voor deze vraag is de data van je organisatie nodig, en Data staat niet bij de tools die je "
                "koos. Kies Data (of Auto) bij Tools en vraag het opnieuw."
            )
        else:
            # nothing found by the chosen sources: a question about a document hears plainly that nothing covers
            # it; anything else gets the Chief of Staff's general answer
            about_doc = (
                decision.reason == "about a document"
                and outcomes.get("documents", chat_outcome.off("")).kind == "declined"
            )
            from auto_ontology.server import ai_budget  # noqa: PLC0415

            from auto_ontology.server import tenancy as _tenancy  # noqa: PLC0415

            _tid = getattr(_tenancy.for_user(asker), "tenant_id", None) if asker else None

            def _general() -> str:
                with ai_budget.for_tenant(_tid, "chat"):
                    return chat_general.answer(
                        asker, request.question, searched=about_doc, context=request.evidence
                    )

            text = await asyncio.to_thread(_general)
        if docs_failed:
            text = chat_outcome.UNAVAILABLE.get(lang, chat_outcome.UNAVAILABLE["en"]) + "\n\n" + text
        line = footer(ran)
        if any(outcomes[t].kind == "failed" for t in ran):
            line += " — unavailable" if lang == "en" else " — niet beschikbaar"
        elif ran:
            line += " — nothing found" if lang == "en" else " — niets gevonden"
        return await _direct_reply(request, http_request, text + line)

    # Block chat when the semantic layer hasn't been built — no connectors/graph
    # run happens. The chat page gates on the status API; this is the backstop.
    if not semantic_layer_calculated():
        raise HTTPException(status_code=409, detail=_SEMANTIC_MISSING_MSG)

    target_db = await asyncio.to_thread(_resolve_chat_target_db, request.target_db)
    # Tenancy: the question may only use the caller's organisation's database (403 for any other, recorded).
    from auto_ontology.server import tenancy

    target_db = await asyncio.to_thread(
        tenancy.tenant_database,
        http_request.headers.get(tenancy.USER_HEADER),
        target_db,
    )

    # Conversation persistence trusts identity forwarded by the private Next.js
    # gateway; only calls that persist (i.e. carry a conversation_id) need it.
    user_id = resolve_internal_user(
        http_request, required=request.conversation_id is not None
    )
    key = (
        f"{user_id}:{request.conversation_id}"
        if request.conversation_id is not None
        else str(uuid.uuid4())
    )

    subject_token = _subject_token(http_request)

    pool = get_pool()
    worker = await asyncio.to_thread(pool.acquire)
    slot = _Slot(
        key=key,
        worker=worker,
        user_id=user_id,
        conversation_id=request.conversation_id,
        analytics_id=None,
        question=request.question,
        client_alive=threading.Event(),
        cancelled=threading.Event(),
        released=threading.Event(),
    )
    slot.client_alive.set()
    slot.tools_lang = lang
    slot.asof = asof
    slot.period_note = chat_periods.note(period, asof, lang) if period and asof else ""
    slot.deck = bool(deck_topic)
    slot.deck_fmt = deck_fmt
    slot.ledger = chat_sql.SqlLedger(
        asker, request.conversation_id, request.question, decision
    )

    try:
        displaced = _try_claim_slot(slot)
    except HTTPException:
        # Lost the race against a still-connected sibling — return the
        # acquired worker to the pool so we don't waste its warm state.
        pool.return_alive(worker)
        raise

    if displaced is not None:
        # Previous client was gone — replace the orphan via the pool so a
        # fresh standby is on its way for the next request.
        displaced.cancelled.set()
        _release(displaced)

    conversation_history: list[dict[str, str | None]] = []
    if request.conversation_id is not None and user_id is not None:
        try:
            prepared = await asyncio.to_thread(
                prepare_conversation,
                conversation_id=request.conversation_id,
                user_id=user_id,
                question=request.question,
                source=http_request.headers.get("x-auto-ontology-source") or "api",
            )
        except ConversationAccessError as exc:
            _release(slot)
            raise HTTPException(
                status_code=404, detail="Conversation not found"
            ) from exc
        except Exception as exc:
            logger.exception("Failed to prepare conversation history")
            _release(slot)
            raise HTTPException(
                status_code=503, detail="Conversation storage unavailable"
            ) from exc

        slot.analytics_id = prepared.analytics_id
        conversation_history = [
            {
                "question": turn.question,
                "response": turn.response,
                "sql_code": turn.sql_code,
            }
            for turn in prepared.history
        ]
    elif user_id is not None:
        try:
            slot.analytics_id = await asyncio.to_thread(
                create_stateless_analytics,
                user_id=user_id,
                question=request.question,
                source=http_request.headers.get("x-auto-ontology-source") or "api",
            )
        except Exception:  # noqa: BLE001 — analytics is best-effort
            logger.exception("Failed to create stateless conversation analytics")

    # ECL Narrator: the reader's dot (voice, instructions, who they are, memories) shapes the wording
    personal = ""
    if user_id is not None:
        try:
            from auto_ontology.server.ecl_dashboard import personal as ecl_personal

            personal = await asyncio.to_thread(ecl_personal.persona_prompt, user_id)
        except Exception:  # noqa: BLE001 — personalisation never blocks an answer
            logger.exception("Could not read the reader's personalisation")
    worker.submit(
        data_question,
        prediction=request.prediction,
        target_db=target_db,
        subject_token=subject_token,
        conversation_history=conversation_history,
        evidence=evidence,
        personal=personal,
        model=request.model,
        tenant_db=target_db,
        sql_allowed=decision.sql_allowed,
        harness_turn=slot.ledger.harness_turn() if slot.ledger is not None else None,
        tenant_id=getattr(
            await asyncio.to_thread(tenancy.for_user, http_request.headers.get(tenancy.USER_HEADER)),
            "tenant_id",
            None,
        ),
    )
    threading.Thread(target=_pump, args=(slot,), daemon=True).start()
    asyncio.create_task(_watch_disconnect(http_request, slot))

    return StreamingResponse(
        _stream_slot(slot),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )


@router.get(
    "/chat/watch",
    response_class=EventStreamResponse,
    responses=SSE_RESPONSES,
)
async def chat_watch(conversation_id: UUID, request: Request) -> StreamingResponse:
    """Reattach to an in-flight run for ``conversation_id``, if any.

    Purely a passive observer: it never submits a question, never touches
    ``client_alive``/``cancelled`` (so it can't trigger or block the 409
    "Conversation in progress" logic in `_try_claim_slot`), and has no
    effect on the run if it disconnects. This is what lets a reloaded or
    reopened browser tab recover the live progress UI (and, once it lands,
    the final answer) for a run it didn't itself start — replaying every
    buffered step from the beginning, then tailing new ones as they arrive.

    If nothing is running for this conversation, the stream ends
    immediately with `[DONE]` and no events, which the frontend treats
    identically to "nothing to resume" — no separate status endpoint
    needed.
    """

    user_id = resolve_internal_user(request, required=True)
    key = f"{user_id}:{conversation_id}"
    with _slot_lock:
        slot = _active_slots.get(key)

    if slot is None:
        return StreamingResponse(
            iter(["data: [DONE]\n\n"]),
            media_type="text/event-stream",
            headers=_SSE_HEADERS,
        )

    return StreamingResponse(
        _stream_slot(slot),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )


@router.post("/chat/cancel", response_model=ChatCancelResponse)
async def chat_cancel(conversation_id: UUID, request: Request) -> dict[str, bool]:
    """Abort the in-flight run for ``conversation_id``, if any.

    Backs the chat UI's Stop button. Without this, stopping only detached
    the browser while the agent kept running and holding the slot, so the
    very next question in the same conversation was rejected with 409.

    Killing the worker makes ``PrewarmedWorker.events()`` return rather
    than raise, so ``_pump`` appends no error event: the run's buffer ends
    with whatever steps completed and the stream closes with ``[DONE]``.
    Consumers therefore see a run that stopped without an answer, and the
    conversation keeps its user turn with no assistant reply.
    """

    user_id = resolve_internal_user(request, required=True)
    key = f"{user_id}:{conversation_id}"
    with _slot_lock:
        slot = _active_slots.get(key)

    if slot is None:
        return {"cancelled": False}

    slot.cancelled.set()
    _release(slot)
    return {"cancelled": True}
