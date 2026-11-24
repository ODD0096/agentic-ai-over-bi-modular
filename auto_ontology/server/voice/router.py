"""Realtime voice routes (Realtime Voice Engine spec §8; slices RV-01 and RV-02).

* ``GET  /api/voice/config``             — the effective voice settings for the caller (platform defaults until RV-04's
  tenant policy and personal preferences exist) and whether the engine answers; no secrets, no internal addresses.
* ``POST /api/voice/session``            — a session for the caller in one conversation: the one-use connect grant and
  the gateway path. One live call per person; refused when the engine's pool is full.
* ``POST /api/voice/session/{id}/end``   — ends it (the owner only; idempotent).
* ``WS   /api/voice/realtime?grant=…``   — the gateway (``gateway.py``); public to the identity middleware because a
  browser WebSocket cannot carry the signed headers: the grant authenticates it.
* ``POST /api/voice/bridge/v1/chat/completions`` — the bridge (``bridge.py``) the speech server calls with
  ``VOICE_BRIDGE_KEY``; public to the identity middleware for the same reason, refused without the key.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Request, WebSocket
from pydantic import BaseModel, Field

from auto_ontology.server import tenancy
from auto_ontology.server.identity import resolve_internal_user

from . import bridge, gateway, grants

router = APIRouter()

# the platform defaults (spec §7.1); RV-04 adds the tenant policy and the person's own overrides on top. The voice is
# British English, female and natural (owner decision 22 Nov 2026, replacing the spec's en-US af_heart): Kokoro
# bf_emma was tried first; bf_isabella now (owner, 22 Nov 2026: "let's try Isabella"); lang code "b"; recognition
# stays English (Parakeet).
DEFAULTS: dict[str, Any] = {
    "engine": "huggingface-s2s",
    "transport": "websocket",
    "input_language": "en-GB",
    "output_language": "en-GB",
    "voice_id": "kokoro:bf_isabella",
    "voice_gender": "female",
    "captions_visible": True,
    "barge_in": True,
    "transcript_display": "live",
    "transcript_persistence": "existing_chat_policy",
    "available_voices": ["kokoro:bf_isabella", "kokoro:bf_emma", "kokoro:af_heart"],
}


def enabled() -> bool:
    return os.environ.get("VOICE_ENABLED", "false").lower() in ("1", "true", "yes")


async def engine_status() -> str:
    """ready / busy / unavailable, from the speech server's pool route (server-side URL only)."""
    ws = gateway.backend_url()
    http_url = ws.replace("ws://", "http://").replace("wss://", "https://").removesuffix("/v1/realtime") + "/v1/pool"
    try:
        async with httpx.AsyncClient(timeout=2) as c:
            r = await c.get(http_url)
        units = r.json().get("units") if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return "unavailable"
    if not isinstance(units, list):
        return "ready" if r.status_code == 200 else "unavailable"
    return "ready" if any(u.get("state") == "idle" for u in units) else "busy"


@router.get("/voice/config")
async def voice_config(request: Request) -> dict:
    """The caller's effective voice settings and the engine's state."""
    resolve_internal_user(request, required=True)
    on = enabled() and bridge.bridge_key() is not None
    return {**DEFAULTS, "enabled": on, "engine_status": await engine_status() if on else "disabled",
            "max_session_seconds": grants.max_seconds()}


class SessionIn(BaseModel):
    conversation_id: str | None = Field(default=None, max_length=100)
    # what the page showed when the call started (Call Notch), passed to the Chief of Staff as untrusted context —
    # the same `evidence` field the chat already takes; never instructions, never sent to the speech server
    evidence: str | None = Field(default=None, max_length=20_000)
    # the agent's name (the page plays its greeting itself; kept for the session record)
    agent_name: str | None = Field(default=None, max_length=40)


@router.post("/voice/session")
async def voice_session(body: SessionIn, request: Request) -> dict:
    """A voice session for the caller, bound to their organisation and this conversation."""
    user = resolve_internal_user(request, required=True)
    if not enabled() or bridge.bridge_key() is None:
        raise HTTPException(503, "Voice is not switched on for this platform.")
    tenant = await asyncio.to_thread(tenancy.for_user, user)
    if tenant is None:
        raise HTTPException(403, "No organisation.")
    try:
        s, connect, _ = grants.open_session(tenant.tenant_id, str(user), body.conversation_id)
        if body.evidence:
            s.meta["evidence"] = body.evidence
        if body.agent_name:
            s.meta["agent_name"] = " ".join(body.agent_name.split())[:40]
    except grants.GrantRejected as exc:
        raise HTTPException(429 if str(exc) == "capacity" else 503,
                            "The voice engine is busy; try again in a moment." if str(exc) == "capacity"
                            else "Voice is not available.") from exc
    return {"session_id": s.id, "grant": connect, "ws_path": "/api/voice/realtime",
            "expires_in": grants.CONNECT_TTL_S, "max_session_seconds": s.max_seconds,
            "conversation_id": s.conversation_id, "config": DEFAULTS}


@router.post("/voice/session/{session_id}/end")
async def voice_session_end(session_id: str, request: Request) -> dict:
    user = resolve_internal_user(request, required=True)
    s = grants.get(session_id)
    if s is None or s.user_id != user:
        raise HTTPException(404, "No such voice session")
    grants.end(session_id)
    return {"session_id": session_id, "status": "ended"}


@router.websocket("/voice/realtime")
async def voice_realtime(ws: WebSocket) -> None:
    await gateway.realtime(ws)


@router.post("/voice/bridge/v1/chat/completions", include_in_schema=False)
async def voice_bridge(request: Request) -> Any:
    return await bridge.chat_completions(request)
