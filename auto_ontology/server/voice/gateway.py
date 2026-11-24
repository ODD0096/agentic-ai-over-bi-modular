"""The realtime voice gateway (Realtime Voice Engine spec §8, §10; slice RV-01).

The browser never reaches the speech server: it opens ``/api/voice/realtime?grant=…`` here, with the one-use connect
grant from ``POST /api/voice/session``. The gateway checks the grant and the page's origin, opens the speech server's
Realtime WebSocket (server-side URL ``VOICE_BACKEND_WS_URL``; no user-chosen address) and relays both ways:

* browser → speech server: only audio (``input_audio_buffer.*``), ``response.cancel`` and a ``session.update`` cut
  down to the audio formats and turn detection. Instructions, tools, conversation items and anything else are
  dropped with an ``error`` event: the person cannot change what the model is told or which tools exist.
* the gateway writes the session's instructions itself (with the bridge grant) before any audio flows.
* speech server → browser: every event, with ``instructions`` removed from session objects (the grant stays here).
* limits: message size, messages per second, the session's maximum length; the session ends when either side
  closes, which revokes its grants.

Nothing is logged of the audio or the transcripts.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from typing import Any

import websockets
from fastapi import WebSocket, WebSocketDisconnect

from . import bridge, grants

logger = logging.getLogger(__name__)

MAX_MESSAGE_BYTES = 256 * 1024
MAX_MESSAGES_PER_S = 120
CLIENT_EVENTS = {
    "input_audio_buffer.append",
    "input_audio_buffer.commit",
    "input_audio_buffer.clear",
    "response.cancel",
    "session.update",
}


def backend_url() -> str:
    return os.environ.get("VOICE_BACKEND_WS_URL", "ws://host.docker.internal:8765/v1/realtime")


def allowed_origins() -> set[str]:
    raw = os.environ.get("VOICE_ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:3005")
    return {o.strip().rstrip("/") for o in raw.split(",") if o.strip()}


def sanitize_session_update(ev: dict[str, Any], bridge_grant: str) -> dict[str, Any]:
    """Keep only the audio settings the browser may choose; the instructions are always the gateway's."""
    s = ev.get("session") or {}
    audio_in = (s.get("audio") or {}).get("input") or {}
    audio_out = (s.get("audio") or {}).get("output") or {}
    keep_in = {k: audio_in[k] for k in ("format", "turn_detection") if k in audio_in}
    keep_out = {k: audio_out[k] for k in ("format",) if k in audio_out}
    exts = [x for x in s.get("extensions") or [] if x == "speech_to_speech.input_audio_transcription.snapshot"]
    out: dict[str, Any] = {"type": "realtime", "instructions": bridge.instructions(bridge_grant),
                           "audio": {"input": keep_in, "output": keep_out}}
    if exts:
        out["extensions"] = exts
    return {"type": "session.update", "session": out}


def scrub(ev: dict[str, Any]) -> dict[str, Any]:
    """An upstream event for the browser: no instructions (they hold the bridge grant)."""
    for key in ("session", "response"):
        obj = ev.get(key)
        if isinstance(obj, dict) and "instructions" in obj:
            obj = dict(obj)
            obj.pop("instructions", None)
            ev = {**ev, key: obj}
    return ev


async def realtime(ws: WebSocket) -> None:
    origin = (ws.headers.get("origin") or "").rstrip("/")
    # refusals are accepted then closed with a code (a refusal before the handshake reaches the browser as an
    # anonymous 1006): the client tells the person why, and nothing is relayed
    if origin not in allowed_origins():
        await ws.accept()
        await ws.close(code=4403, reason="origin")
        return
    token = ws.query_params.get("grant") or ""
    try:
        claims = grants.verify(token, "ws")
    except grants.GrantRejected as exc:
        await ws.accept()
        await ws.close(code=4401, reason=f"grant: {exc}")
        return
    sid = str(claims["sid"])
    session = grants.get(sid)
    bridge_grant = session.meta.get("bridge_grant") if session else None
    await ws.accept()
    if not session or not bridge_grant:
        await ws.close(code=4401, reason="session")
        return
    grants.mark_connected(sid)
    deadline = session.started_at + session.max_seconds
    try:
        upstream = await websockets.connect(backend_url(), max_size=None, open_timeout=10)
    except Exception:  # noqa: BLE001 — the speech server is down: say so, never fall back
        logger.warning("voice gateway: speech server unreachable at %s", backend_url())
        await ws.send_text(json.dumps({"type": "error", "error": {"type": "engine_unavailable",
                                                                    "message": "The voice engine is not running."}}))
        await ws.close(code=4503, reason="engine")
        grants.end(sid, "engine_unavailable")
        return
    await upstream.send(json.dumps(sanitize_session_update({"session": {}}, bridge_grant)))
    async def from_browser() -> None:
        window, count = time.monotonic(), 0
        while True:
            raw = await ws.receive_text()
            now = time.monotonic()
            if now - window >= 1.0:
                window, count = now, 0
            count += 1
            if count > MAX_MESSAGES_PER_S or len(raw) > MAX_MESSAGE_BYTES:
                await ws.send_text(json.dumps({"type": "error", "error": {"type": "rate_limited"}}))
                continue
            try:
                ev = json.loads(raw)
            except ValueError:
                continue
            kind = ev.get("type")
            if kind not in CLIENT_EVENTS:
                await ws.send_text(json.dumps({"type": "error", "error": {"type": "event_not_allowed", "event": kind}}))
                continue
            if kind == "session.update":
                ev = sanitize_session_update(ev, bridge_grant)
            await upstream.send(json.dumps(ev))

    async def from_engine() -> None:
        async for raw in upstream:
            if isinstance(raw, bytes):
                continue
            try:
                ev = json.loads(raw)
            except ValueError:
                continue
            await ws.send_text(json.dumps(scrub(ev)))

    async def timer() -> None:
        await asyncio.sleep(max(0.0, deadline - time.time()))

    tasks = [asyncio.create_task(t) for t in (from_browser(), from_engine(), timer())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    except WebSocketDisconnect:
        pass
    finally:
        for t in tasks:
            t.cancel()
        await upstream.close()
        try:
            await ws.close()
        except Exception:  # noqa: BLE001 — already closed by the browser
            pass
        grants.end(sid)
