"""The Frontier Voice Agent Bridge (Realtime Voice Engine spec §4 "Hoofdkeuze", slice RV-02).

The speech server (Hugging Face speech-to-speech, ``--llm_backend chat-completions``) calls this OpenAI-compatible
endpoint as its language model. It is not a model: it asks the existing Chief of Staff, through the same
``POST /api/chat/completions`` the chat uses, as the user of the voice session, in that session's conversation — so
the answer, its permissions, its tools, its evidence and its persistence are the chat's own — and streams back a
spoken form of that answer.

* Server-to-server only: the speech server presents ``VOICE_BRIDGE_KEY`` (≥ 32 characters, server-side env).
* The caller is the session's bridge grant, which the gateway wrote into the system instructions; it is read from
  system messages only, never from what the person said, and is refused once the session has ended.
* Fail closed: without a live grant, or when the Chief of Staff does not answer, the bridge speaks a fixed sentence
  and gives no answer of its own. The speech server's own model is never asked.
* The spoken text is the verified answer with its markup removed (:func:`speakable`); figures, units, periods and
  names are left exactly as written. The full answer stays in the conversation, with its evidence.
* When the Chief of Staff has not answered within ``VOICE_ACK_AFTER_S`` (1.5 s), one fixed sentence is spoken
  ("One moment, I'm checking that."; owner decision 22 Nov 2026): it is not part of the answer and never a figure, and
  it commits the person's turn on the speech server at once (its turns stay reopenable until the first words).
* While the Chief of Staff works, an SSE comment is sent every few seconds, so the speech server's 20-second read
  timeout does not end a long answer. When the speech server drops the call, the wait for the answer is cancelled.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import os
import re
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from auto_ontology.server import identity

from . import grants

logger = logging.getLogger(__name__)

GRANT_RE = re.compile(r"\[\[frontier-voice-grant:([A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+)\]\]")
KEEPALIVE_S = 5.0
UNAVAILABLE = "I could not get a verified answer to that right now. Please try again, or ask in the chat."
ACKNOWLEDGEMENT = "One moment, I'm checking that."



def ack_after() -> float:
    """Seconds without an answer before the acknowledgement is spoken (``VOICE_ACK_AFTER_S``, default 1.5)."""
    return float(os.environ.get("VOICE_ACK_AFTER_S", "1.5"))
MODEL = "frontier-chief-of-staff"


def bridge_key() -> str | None:
    k = os.environ.get("VOICE_BRIDGE_KEY") or ""
    return k if len(k) >= 32 else None


def instructions(bridge_grant: str) -> str:
    """The session instructions the gateway sets: the grant, and nothing the browser chose."""
    return (
        "You are the voice of the Frontier Finance Chief of Staff. "
        f"[[frontier-voice-grant:{bridge_grant}]]"
    )


def speakable(text: str) -> str:
    """The answer as it is read aloud: markup and citations out, every word and figure as written."""
    # the Chief of Staff's choices ("question\n\nA · B · C", sidekick_chat._text_of) are read as numbered options, so
    # "two" or "option one" is enough to answer (owner, 22 Nov 2026)
    def _options(m: re.Match[str]) -> str:
        items = [x.strip() for x in m.group(1).split("·") if x.strip()]
        spoken = " ".join(f"Option {i}, {x.rstrip('.')}." for i, x in enumerate(items, 1))
        return f"\n\n{spoken} Or tell me something else."

    text = re.sub(r"\n\n([^\n]*·[^\n]*)\s*$", _options, text)
    # the answer's own checks ("Checks: the figure is in USD millions …") are for reading in the chat, not hearing
    t = re.sub(r"(?ms)^\s*Checks:.*?(?=\n\s*\n|\Z)", " ", text)
    t = re.sub(r"```.*?```", " ", t, flags=re.S)  # code (SQL) is shown in the chat, not read
    t = re.sub(r"\[(?:[a-z_]+:[^\]\s]+)\]", "", t)  # citations like [table:id] stay in the chat
    t = re.sub(r"^\s*\|.*\|\s*$", " ", t, flags=re.M)  # table rows: the chart/table is in the chat
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)  # images
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)  # links: their words
    t = re.sub(r"^\s{0,3}#{1,6}\s*", "", t, flags=re.M)
    t = re.sub(r"^\s*[-*•]\s+", "", t, flags=re.M)
    t = t.replace("**", "").replace("__", "").replace("`", "")
    t = re.sub(r"(?<!\w)[*_](?=\S)|(?<=\S)[*_](?!\w)", "", t)
    t = re.sub(r"\s*\n\s*", " ", t)
    return re.sub(r"\s{2,}", " ", t).strip()


def _check_key(request: Request) -> None:
    key = bridge_key()
    got = (request.headers.get("authorization") or "").removeprefix("Bearer ").strip()
    if not key or not hmac.compare_digest(got.encode(), key.encode()):
        raise HTTPException(401, "Not the speech server")


def _grant_from(messages: list[dict[str, Any]]) -> str | None:
    for m in messages:
        if m.get("role") not in ("system", "developer"):
            continue
        c = m.get("content")
        text = c if isinstance(c, str) else " ".join(p.get("text", "") for p in c or [] if isinstance(p, dict))
        found = GRANT_RE.search(text or "")
        if found:
            return found.group(1)
    return None


def _question(messages: list[dict[str, Any]]) -> str:
    for m in reversed(messages):
        if m.get("role") == "user":
            c = m.get("content")
            if isinstance(c, str):
                return c.strip()
            return " ".join(p.get("text", "") for p in c or [] if isinstance(p, dict) and p.get("type") == "text").strip()
    return ""


def _chunk(cid: str, delta: dict[str, Any], finish: str | None = None) -> bytes:
    frame = {"id": cid, "object": "chat.completion.chunk", "created": int(time.time()), "model": MODEL,
             "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
    return f"data: {json.dumps(frame)}\n\n".encode()


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text)
    return [p + " " for p in parts if p]


async def _ask_chief(user_id: str, conversation_id: str | None, question: str,
                     evidence: str | None = None) -> tuple[str | None, str | None]:
    """The Chief of Staff's answer through the chat's own endpoint, as this user: (text, error code)."""
    base = os.environ.get("VOICE_INTERNAL_API_URL", "http://127.0.0.1:3001")
    headers = {**identity.signed_headers(user_id), "x-auto-ontology-source": "voice"}
    body: dict[str, Any] = {"question": question, "conversation_id": conversation_id}
    if evidence:
        body["evidence"] = evidence
    answer: str | None = None
    try:
        async with httpx.AsyncClient(base_url=base, timeout=httpx.Timeout(300, connect=10)) as http:
            async with http.stream("POST", "/api/chat/completions", json=body, headers=headers) as r:
                if r.status_code != 200:
                    return None, f"chat_{r.status_code}"
                async for line in r.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = line[6:]
                    if data == "[DONE]":
                        break
                    try:
                        ev = json.loads(data)
                    except ValueError:
                        continue
                    if ev.get("type") == "result":
                        answer = ((ev.get("answer") or {}).get("response") or "").strip()
                    elif ev.get("type") == "error":
                        return None, "chat_error"
    except httpx.HTTPError:
        logger.warning("voice bridge: the chat did not answer", exc_info=True)
        return None, "chat_unreachable"
    return (answer, None) if answer else (None, "no_answer")


async def chat_completions(request: Request) -> Any:
    _check_key(request)
    body = await request.json()
    messages = body.get("messages") or []
    stream = bool(body.get("stream"))
    cid = f"chatcmpl-voice-{uuid.uuid4().hex[:16]}"
    token = _grant_from(messages)
    claims = None
    if token:
        try:
            claims = grants.verify(token, "bridge")
        except grants.GrantRejected as exc:
            logger.info("voice bridge: grant refused (%s)", exc)
    if not stream:
        # the speech server's warm-up and history compaction: no session, never a business answer
        return JSONResponse({"id": cid, "object": "chat.completion", "created": int(time.time()), "model": MODEL,
                             "choices": [{"index": 0, "message": {"role": "assistant", "content": ""},
                                          "finish_reason": "stop"}]})
    question = _question(messages)

    async def gen() -> AsyncIterator[bytes]:
        yield _chunk(cid, {"role": "assistant"})
        task: asyncio.Task | None = None
        try:
            if claims is None or not question:
                text, err = None, "no_grant" if claims is None else "no_question"
            else:
                sess = grants.get(str(claims["sid"]))
                evidence = sess.meta.get("evidence") if sess else None
                task = asyncio.create_task(_ask_chief(str(claims["uid"]), claims.get("cid"), question, evidence))
                try:
                    await asyncio.wait_for(asyncio.shield(task), timeout=ack_after())
                except asyncio.TimeoutError:
                    # owner decision 22 Nov 2026: a short fixed acknowledgement while the Chief of Staff works; it is
                    # spoken only (never part of the answer in the chat) and commits the person's turn at once
                    # the speech server speaks a sentence only once the next one has begun (speech-to-speech 1.1.0
                    # sent_tokenize): an ellipsis opens that next one, so the acknowledgement is heard at once
                    yield _chunk(cid, {"content": ACKNOWLEDGEMENT + " … "})
                while not task.done():
                    try:
                        await asyncio.wait_for(asyncio.shield(task), timeout=KEEPALIVE_S)
                    except asyncio.TimeoutError:
                        yield b": the Chief of Staff is working\n\n"
                text, err = task.result()
            if err:
                logger.info("voice bridge: no verified answer (%s)", err)
                s = grants.get(str(claims["sid"])) if claims else None
                if s:
                    s.last_error_code = err
            for sentence in _sentences(speakable(text) if text else UNAVAILABLE):
                yield _chunk(cid, {"content": sentence})
            yield _chunk(cid, {}, "stop")
            yield b"data: [DONE]\n\n"
        finally:
            # the speech server dropped the call (the person resumed or interrupted): stop waiting for the answer
            if task is not None and not task.done():
                task.cancel()

    return StreamingResponse(gen(), media_type="text/event-stream")
