"""The main chat answered by the Sidekick (ADR-21), when the server and the organisation switch it on.

``FRONTIER_HARNESS_RUNTIME=1`` on the server and *Sidekick on* in Admin → Agents → Sidekick: the chat message goes to
the Sidekick instead of the text-to-SQL agent. The steps stream as ``tool_step`` events while it works; the answer is a
``result`` event like any other and is saved in the conversation. When the Sidekick waits on the person (a question,
or a draft to keep or discard), the ``result`` carries ``answer.sidekick.pending`` and the person's reply goes to
``POST /chat/sidekick/{thread_id}/answer``, which streams the rest the same way.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import queue
import threading
import time
import uuid
from typing import Any, AsyncIterator, Callable

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

router = APIRouter()

_SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
_DONE = object()


def runtime_on() -> bool:
    return os.environ.get("FRONTIER_HARNESS_RUNTIME", "") == "1"


def enabled_for(user_id: str | None) -> bool:
    """Whether this person's chat goes to the Sidekick: the server flag, the harness flag and their organisation."""
    if not user_id or not runtime_on():
        return False
    try:
        from auto_ontology.harness import flags  # noqa: PLC0415
        from auto_ontology.harness.sidekick import settings  # noqa: PLC0415
        from auto_ontology.server import tenancy  # noqa: PLC0415

        tenant = tenancy.for_user(user_id)
        return bool(flags.harness_enabled() and tenant and settings.get(tenant.tenant_id, "sidekick.enabled"))
    except Exception:  # noqa: BLE001 — unknown: the ordinary chat answers
        logger.warning("Sidekick switch unreadable", exc_info=True)
        return False


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, default=str)}\n\n"


def _text_of(result: dict[str, Any]) -> str:
    pending = result.get("pending")
    if not pending:
        return result.get("answer") or ""
    if pending.get("kind") == "question":
        choices = pending.get("choices") or []
        return pending.get("question", "") + ("\n\n" + " · ".join(choices) if choices else "")
    return pending.get("summary") or ""


_INFO_DDL = """
CREATE TABLE IF NOT EXISTS {s}.sidekick_message (
    message_id text PRIMARY KEY,
    conversation_id text NOT NULL,
    user_id text NOT NULL,
    info jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS sidekick_message_conversation ON {s}.sidekick_message (conversation_id, user_id);
"""


def _info_store() -> Any:
    from auto_ontology.harness.rag import store  # noqa: PLC0415

    store.ensure_ledger()
    key = (store.schema_name(), "sidekick_message")
    if key not in store._ready:  # noqa: SLF001
        store._run_ddl(_INFO_DDL)  # noqa: SLF001
        store._ready.add(key)  # noqa: SLF001
    return store


def save_info(message_id: str, conversation_id: Any, user_id: str, info: dict[str, Any]) -> None:
    """The Sidekick's steps and what it waits on, kept with the saved answer so a reload shows them again."""
    store = _info_store()
    with store.connect(autocommit=True) as c:
        c.execute(
            store.sql.SQL("INSERT INTO {} (message_id, conversation_id, user_id, info) VALUES (%s,%s,%s,%s::jsonb) "
                          "ON CONFLICT (message_id) DO NOTHING").format(store.q("sidekick_message")),
            (message_id, str(conversation_id), user_id, json.dumps(info, default=str)),
        )


def infos(conversation_id: str, user_id: str) -> dict[str, Any]:
    """The Sidekick info of every answer in this person's own conversation, by message id."""
    from auto_ontology.infra.postgres import FRONTEND_SCHEMA, get_postgres_connection_string  # noqa: PLC0415
    import psycopg  # noqa: PLC0415

    with psycopg.connect(get_postgres_connection_string(), connect_timeout=3) as conn:
        own = conn.execute(
            f"SELECT 1 FROM {FRONTEND_SCHEMA}.conversations WHERE id = %s AND user_id = %s",  # noqa: S608
            (conversation_id, user_id),
        ).fetchone()
    if own is None:
        return {}
    store = _info_store()
    with store.connect() as c:
        rows = c.execute(
            store.sql.SQL("SELECT message_id, info FROM {} WHERE conversation_id=%s AND user_id=%s").format(
                store.q("sidekick_message")),
            (conversation_id, user_id),
        ).fetchall()
    return {r[0]: r[1] for r in rows}


def _info(result: dict[str, Any]) -> dict[str, Any]:
    return {"thread_id": result["thread_id"], "pending": result.get("pending"),
            "tools_used": result.get("tools_used") or [], "steps": result.get("steps") or [],
            "team": result.get("team") or [], "figure_check": result.get("figure_check"),
            "precheck": result.get("precheck"), "mode": result.get("mode"),
            "skills": result.get("skills") or [], "replayed": bool(result.get("replayed"))}


def _away(user_id: str, conversation_id: Any, question: str) -> Away:
    """What the person is told when they left before the answer (H5 FF-H5-01): a notification that opens the original
    conversation — ready (only when the answer was stored), waiting for their answer, or could not finish."""

    def tell(message_id: str | None, result: dict[str, Any] | None, error: BaseException | None) -> None:
        from auto_ontology.harness.identity import context_for_user  # noqa: PLC0415
        from auto_ontology.server.work import items  # noqa: PLC0415

        about = " ".join(question.split())[:120]
        href = f"/chat?focus={conversation_id}" if conversation_id else "/chat"
        if error is not None:
            kind, body, key = "chief_of_staff_failed", f"The Chief of Staff could not finish: {about}", uuid.uuid4().hex
        elif result and (result.get("pending") or {}).get("kind") == "question":
            kind, key = "chief_of_staff_waiting", f"{result['thread_id']}:{result['pending'].get('question_id', '')}"
            body = f"The Chief of Staff is waiting for your answer: {result['pending'].get('question', '')}"
        elif result and message_id:
            kind, body, key = "chief_of_staff_ready", f"Your answer is ready: {about}", f"{result['thread_id']}:{message_id}"
        else:
            return  # nothing stored, nothing waiting: never a "ready" without an answer
        items.notify_user(context_for_user(user_id).tenant_id, user_id, kind, body[:300], href, f"cos:{key}")

    return tell


#: how long a run whose listener left may still take before it is given up (its own limits end it sooner)
AWAY_WAIT_S = 30 * 60
#: a run at least this long is a long task: its end is announced in the bell. The web app's proxy keeps reading a
#: stream after the browser left, so "the listener left" is not seen here; the chat marks the announcement read when
#: the person sees the answer arrive (POST /work/notifications/read?href=…), so only the absent find it unread.
LONG_RUN_S = 20.0

Away = Callable[[str | None, "dict[str, Any] | None", "BaseException | None"], None]


async def _stream(run: Callable[[Callable[[dict[str, Any]], None]], dict[str, Any]],
                  persist: Callable[[str, dict[str, Any]], str | None],
                  away: Away | None = None) -> AsyncIterator[str]:
    """Run *run* in a thread; yield each step as it happens, then the result; persist the text of the result.

    *away* announces the end of a long run (H5 FF-H5-01): the stored message id and the result, or the error. It is
    told when the run took at least ``LONG_RUN_S`` (before the result is sent, so the chat can mark it seen), and
    always when the listener left first (an API client that closed the stream): the run goes on, its answer is still
    stored once it exists, then announced. Nothing is said to be ready that was not stored."""
    q: queue.Queue[Any] = queue.Queue()
    box: dict[str, Any] = {}
    ended = threading.Event()
    lock = threading.Lock()
    state = {"persisted": False, "message_id": None}

    def work() -> None:
        try:
            box["result"] = run(q.put)
        except Exception as exc:  # noqa: BLE001 — reported to the person as an error event
            box["error"] = exc
        finally:
            q.put(_DONE)
            ended.set()

    def persist_once() -> str | None:
        """Store the answer once (the stream and the away path may both try); a replayed answer is not stored."""
        with lock:
            if state["persisted"] or "result" not in box:
                return state["message_id"]
            state["persisted"] = True
        result = box["result"]
        if result.get("replayed"):
            return None
        state["message_id"] = persist(_text_of(result), _info(result))
        return state["message_id"]

    def after_leaving() -> None:
        ended.wait(AWAY_WAIT_S)
        try:  # the answer is kept whether or not anyone is told; then the person is told
            message_id = persist_once() if "result" in box else None
            if away is not None:
                if "result" in box:
                    away(message_id, box["result"], None)
                else:
                    away(None, None, box.get("error") or TimeoutError("the run did not end"))
        except Exception:  # noqa: BLE001 — a notification must not raise in a background thread
            logger.exception("The Chief of Staff answer could not be kept or announced")

    started = time.monotonic()
    threading.Thread(target=work, daemon=True, name="sidekick-run").start()
    finished = False

    def announce_if_long(message_id: str | None, result: dict[str, Any] | None, error: BaseException | None) -> None:
        if away is not None and time.monotonic() - started >= LONG_RUN_S:
            try:
                away(message_id, result, error)
            except Exception:  # noqa: BLE001 — the answer goes out even when the bell cannot be written
                logger.exception("The Chief of Staff answer could not be announced")
    try:
        while True:
            item = await asyncio.to_thread(q.get)
            if item is _DONE:
                break
            yield _sse(item)
        if "error" in box:
            from auto_ontology.harness.sidekick.agent import RunError  # noqa: PLC0415

            exc = box["error"]
            message = str(exc) if isinstance(exc, RunError) else "The Chief of Staff could not finish this answer."
            if not isinstance(exc, RunError):
                logger.error("Sidekick run failed", exc_info=exc)
            event: dict[str, Any] = {"type": "error", "message": message}
            if isinstance(exc, RunError) and exc.retry_thread:
                event["retry_thread"] = exc.retry_thread  # the run is kept: Try again continues it
            await asyncio.to_thread(announce_if_long, None, None, exc)
            finished = True
            yield _sse(event)
            yield "data: [DONE]\n\n"
            return
        result = box["result"]
        text = _text_of(result)
        info = _info(result)
        message_id: str | None = None
        try:  # an answer sent again gets the stored result back; it is not stored a second time
            message_id = await asyncio.to_thread(persist_once)
        except Exception:  # noqa: BLE001 — persistence must not break the stream
            logger.exception("Failed to persist the Sidekick answer")
        await asyncio.to_thread(announce_if_long, message_id, result, None)
        finished = True
        # the stored answer's id: the AI workspace asks the answer judge about it (answer_judge)
        yield _sse({"type": "result", "answer": {"response": text, "sidekick": info, "message_id": message_id}})
        yield "data: [DONE]\n\n"
    finally:
        if not finished:  # the listener left before the end: the run goes on, its answer is kept and announced
            threading.Thread(target=after_leaving, daemon=True, name="sidekick-away").start()


def reply(question: str, conversation_id: Any, user_id: str, lang: str, source: str,
          evidence: str | None = None) -> StreamingResponse:
    """The chat answer by the Sidekick for a new message (called by the chat route). *evidence* (e.g. what the person
    sees on screen during a call) is given to the agent with the question, never stored as part of the message."""
    from auto_ontology.harness.sidekick import agent  # noqa: PLC0415
    from auto_ontology.server.chat.conversation_dal import (  # noqa: PLC0415
        persist_assistant_result,
        prepare_conversation,
    )

    analytics_id: list[str] = []
    if conversation_id is not None:
        prepared = prepare_conversation(conversation_id=conversation_id, user_id=user_id, question=question,
                                        source=source)
        analytics_id.append(prepared.analytics_id)

    def persist(text: str, info: dict[str, Any]) -> str | None:
        if conversation_id is not None and text:
            mid = str(uuid.uuid4())
            persist_assistant_result(conversation_id=conversation_id, user_id=user_id, analytics_id=analytics_id[0],
                                     response=text, sql_code=None, message_id=mid)
            save_info(mid, conversation_id, user_id, info)
            return mid
        return None

    def run(emit: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
        # the screen is context, not the person's words: kept out of the data check and the stored question, and
        # marked untrusted for the lead (agent._untrusted)
        return agent.start(user_id, question, conversation_id=str(conversation_id) if conversation_id else None,
                           lang="nl" if lang == "nl" else "en", emit=emit, context=evidence)

    return StreamingResponse(_stream(run, persist, away=_away(user_id, conversation_id, question)),
                             media_type="text/event-stream", headers=_SSE_HEADERS)


class AnswerIn(BaseModel):
    answer: str | None = Field(default=None, min_length=1, max_length=1000)
    proposal_id: str | None = Field(default=None, pattern=r"^pr_[0-9a-f]{32}$")
    keep: bool | None = None
    retry: bool | None = None  # Try again: continue a run the model left unfinished
    # the question answered (H4): an answer to a closed question is refused, the same answer again is not run twice
    question_id: str | None = Field(default=None, pattern=r"^q_[0-9a-f]{16}$")
    conversation_id: str | None = Field(default=None, max_length=100)
    lang: str = Field(default="en", pattern="^(en|nl)$")


@router.post("/chat/sidekick/{thread_id}/answer")
async def answer(thread_id: str, body: AnswerIn, http_request: Request) -> StreamingResponse:
    """The person's reply to a waiting Sidekick run (an answer, or Keep / Discard of a draft); the rest streams."""
    from auto_ontology.harness.sidekick import agent  # noqa: PLC0415
    from auto_ontology.server.chat.conversation_dal import (  # noqa: PLC0415
        persist_assistant_result,
        prepare_conversation,
    )
    from auto_ontology.server.identity import resolve_internal_user  # noqa: PLC0415

    user_id = resolve_internal_user(http_request, required=True)
    if not enabled_for(user_id):
        raise HTTPException(status_code=404, detail="The Chief of Staff is not on for your organisation.")
    if body.retry:
        reply_value: Any = agent.RETRY
        said = "Try again"
    elif body.proposal_id is not None and body.keep is not None:
        reply_value = {"proposal_id": body.proposal_id, "keep": body.keep}
        said = ("Keep" if body.keep else "Discard")
    elif body.answer is not None:
        reply_value, said = body.answer, body.answer
    else:
        raise HTTPException(status_code=422,
                            detail="Give an answer, a proposal_id with keep true or false, or retry true.")
    analytics_id: list[str] = []
    if body.conversation_id:
        prepared = await asyncio.to_thread(prepare_conversation, conversation_id=body.conversation_id,
                                           user_id=user_id, question=said, source="web")
        analytics_id.append(prepared.analytics_id)

    def persist(text: str, info: dict[str, Any]) -> str | None:
        if body.conversation_id and text:
            mid = str(uuid.uuid4())
            persist_assistant_result(conversation_id=body.conversation_id, user_id=user_id,
                                     analytics_id=analytics_id[0], response=text, sql_code=None, message_id=mid)
            save_info(mid, body.conversation_id, user_id, info)
            return mid
        return None

    def run(emit: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
        return agent.resume(user_id, thread_id, reply_value, lang=body.lang, emit=emit, question_id=body.question_id)

    return StreamingResponse(_stream(run, persist, away=_away(user_id, body.conversation_id, said)),
                             media_type="text/event-stream", headers=_SSE_HEADERS)


class JudgeIn(BaseModel):
    again: bool = False  # judge again instead of returning the stored verdict


@router.post("/chat/sidekick/messages/{message_id}/judge")
async def judge_answer(message_id: str, body: JudgeIn, http_request: Request) -> dict[str, Any]:
    """LLM as a judge of one of the caller's Chief of Staff answers that used a team: how the lead used each agent's
    answer, scored on a fixed rubric by a different model (``answer_judge``). Reads and grades; changes nothing."""
    from auto_ontology.server import tenancy  # noqa: PLC0415
    from auto_ontology.server.chat import answer_judge  # noqa: PLC0415
    from auto_ontology.server.identity import resolve_internal_user  # noqa: PLC0415

    user_id = resolve_internal_user(http_request, required=True)
    tenant = await asyncio.to_thread(tenancy.for_user, user_id)
    if tenant is None:
        raise HTTPException(status_code=403, detail="No organisation for this caller.")
    try:
        return await asyncio.to_thread(answer_judge.judge, message_id, user_id, tenant.tenant_id,
                                       getattr(tenant, "display_name", None) or tenant.tenant_id, again=body.again)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/chat/sidekick/conversations/{conversation_id}")
async def conversation_infos(conversation_id: str, http_request: Request) -> dict[str, Any]:
    """The Sidekick's steps and waiting card per answer of the caller's own conversation (for a reload)."""
    from auto_ontology.server import tenancy  # noqa: PLC0415
    from auto_ontology.server.identity import resolve_internal_user  # noqa: PLC0415

    user_id = resolve_internal_user(http_request, required=True)
    if await asyncio.to_thread(tenancy.for_user, user_id) is None:
        raise HTTPException(status_code=403, detail="No organisation for this caller.")
    return {"messages": await asyncio.to_thread(infos, conversation_id, user_id)}


def proactive_items(user_id: str) -> dict[str, Any]:
    """What the Chief of Staff brings up by itself (product owner, 19 Nov 2026): the largest movements in the
    organisation's dashboard KPIs (packs.home.cards — worst first, with how each is derived), each with a recommended
    question the person can hand to the Chief of Staff in one click. Only when the Chief of Staff is on."""
    from auto_ontology.server import tenancy  # noqa: PLC0415
    from auto_ontology.server.packs import home  # noqa: PLC0415

    if not enabled_for(user_id):
        return {"enabled": False, "items": []}
    tenant = tenancy.for_user(user_id)
    seen: set[str] = set()
    items = []
    for c in home.cards(tenant):
        head = str(c.get("headline") or "")
        if not head or head in seen:
            continue
        seen.add(head)
        items.append({
            "severity": c.get("severity") or "low",
            "title": c.get("tile_name") or "",
            "headline": head,
            "derived": c.get("derived") or "",
            "href": c.get("href"),
            "prompt": f"Explain this movement and recommend what we should do: {head}",
        })
    return {"enabled": True, "items": items[:3]}


@router.get("/chat/sidekick/agents")
async def agents(http_request: Request) -> dict[str, Any]:
    """The empty chat's grid of top agents (owner, 20 Nov 2026), only when the Chief of Staff is on."""
    from auto_ontology.server import tenancy  # noqa: PLC0415
    from auto_ontology.server.identity import resolve_internal_user  # noqa: PLC0415
    from auto_ontology.server.packs import home  # noqa: PLC0415

    user_id = resolve_internal_user(http_request, required=True)
    if not await asyncio.to_thread(enabled_for, user_id):
        return {"enabled": False, "agents": []}
    tenant = await asyncio.to_thread(tenancy.for_user, user_id)
    if tenant is None:
        raise HTTPException(status_code=403, detail="No organisation for this caller.")
    try:
        cards = await asyncio.to_thread(home.agent_cards, tenant)
    except Exception:  # noqa: BLE001 — the empty chat still works without the grid
        logger.warning("agent grid not built", exc_info=True)
        return {"enabled": True, "agents": []}
    return {"enabled": True, "agents": cards}


@router.get("/chat/sidekick/proactive")
async def proactive(http_request: Request) -> dict[str, Any]:
    from auto_ontology.server.identity import resolve_internal_user  # noqa: PLC0415

    user_id = resolve_internal_user(http_request, required=True)
    try:
        return await asyncio.to_thread(proactive_items, user_id)
    except Exception:  # noqa: BLE001 — nothing to bring up rather than an error on the chat page
        logger.warning("proactive items unavailable", exc_info=True)
        return {"enabled": False, "items": []}
