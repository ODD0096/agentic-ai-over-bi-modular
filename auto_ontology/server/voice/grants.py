"""Voice session grants (Realtime Voice Engine spec §8, §10; slices RV-01 and RV-02).

A voice session is bound to one tenant, one user and one conversation. The backend issues two short tokens for it,
signed with a key derived from ``INTERNAL_IDENTITY_SECRET`` (so nothing new is shared with the frontend):

* a **connect grant** (audience ``ws``, 60 s, one use): the browser presents it once when it opens the realtime
  WebSocket on the gateway; a browser WebSocket cannot carry the signed identity headers;
* a **bridge grant** (audience ``bridge``, the session's maximum length): the gateway writes it into the speech
  server's session instructions, and the bridge accepts a model call only with a live one. It never reaches the
  browser.

Sessions live in this process (the API runs one worker; spec §10 "server revocable"): ending one revokes both grants.
Fail closed: without the secret no grant is issued and none is believed.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from auto_ontology.server import identity

CONNECT_TTL_S = 60
_lock = threading.Lock()
_used_nonces: dict[str, float] = {}


class GrantRejected(Exception):
    """A grant that is missing, forged, expired, used twice or of an ended session."""


@dataclass
class VoiceSession:
    id: str
    tenant_id: str
    user_id: str
    conversation_id: str | None
    started_at: float
    max_seconds: int
    status: str = "issued"  # issued → connected → ended
    ended_at: float | None = None
    last_error_code: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)


_sessions: dict[str, VoiceSession] = {}


def max_seconds() -> int:
    return int(os.environ.get("VOICE_SESSION_MAX_SECONDS", "1800"))


def max_parallel() -> int:
    """Concurrent sessions this server takes: the speech server's pool (spec §11 VOICE_MAX_PARALLEL_LOCAL)."""
    return int(os.environ.get("VOICE_MAX_PARALLEL_LOCAL", "1"))


def _key() -> bytes:
    raw = os.environ.get(identity.SECRET_ENV) or ""
    if len(raw) < identity.MIN_SECRET_LENGTH:
        raise GrantRejected("voice grants need INTERNAL_IDENTITY_SECRET")
    return hmac.new(raw.encode(), b"frontier-voice-grant-v1", hashlib.sha256).digest()


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _sign(claims: dict[str, Any]) -> str:
    body = _b64(json.dumps(claims, separators=(",", ":"), sort_keys=True).encode())
    sig = _b64(hmac.new(_key(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def _live(now: float) -> list[VoiceSession]:
    return [s for s in _sessions.values() if s.status != "ended" and now - s.started_at < s.max_seconds]


def open_session(tenant_id: str, user_id: str, conversation_id: str | None) -> tuple[VoiceSession, str, str]:
    """A new session and its two grants; refused when the user already has one or the server is full."""
    now = time.time()
    with _lock:
        live = _live(now)
        for s in live:
            if s.user_id == user_id and s.tenant_id == tenant_id:
                # one live call per person: a second tab takes over, the first is ended (no double microphone)
                s.status, s.ended_at = "ended", now
        live = _live(now)
        if len(live) >= max_parallel():
            raise GrantRejected("capacity")
        s = VoiceSession(secrets.token_urlsafe(12), tenant_id, user_id, conversation_id, now, max_seconds())
        _sessions[s.id] = s
    base = {"sid": s.id, "tid": tenant_id, "uid": user_id, "cid": conversation_id, "v": 1}
    connect = _sign({**base, "aud": "ws", "exp": int(now) + CONNECT_TTL_S, "n": secrets.token_urlsafe(9)})
    bridge = _sign({**base, "aud": "bridge", "exp": int(now) + s.max_seconds})
    s.meta["bridge_grant"] = bridge  # the gateway writes it into the speech server's instructions
    return s, connect, bridge


def verify(token: str, aud: str, *, now: float | None = None) -> dict[str, Any]:
    now = time.time() if now is None else now
    try:
        body, sig = token.split(".", 1)
    except ValueError as exc:
        raise GrantRejected("malformed") from exc
    want = _b64(hmac.new(_key(), body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(want, sig):
        raise GrantRejected("signature")
    claims = json.loads(_unb64(body))
    if claims.get("aud") != aud:
        raise GrantRejected("audience")
    if int(claims.get("exp", 0)) < now:
        raise GrantRejected("expired")
    s = _sessions.get(str(claims.get("sid")))
    if s is None or s.status == "ended" or s.user_id != claims.get("uid") or s.tenant_id != claims.get("tid"):
        raise GrantRejected("session")
    if aud == "ws":
        with _lock:
            for n, exp in list(_used_nonces.items()):
                if exp < now:
                    del _used_nonces[n]
            if claims.get("n") in _used_nonces:
                raise GrantRejected("used")
            _used_nonces[str(claims.get("n"))] = float(claims["exp"])
    return claims


def get(session_id: str) -> VoiceSession | None:
    return _sessions.get(session_id)


def end(session_id: str, error: str | None = None) -> VoiceSession | None:
    with _lock:
        s = _sessions.get(session_id)
        if s and s.status != "ended":
            s.status, s.ended_at, s.last_error_code = "ended", time.time(), error
        return s


def mark_connected(session_id: str) -> None:
    s = _sessions.get(session_id)
    if s and s.status == "issued":
        s.status = "connected"


def reset_for_tests() -> None:
    with _lock:
        _sessions.clear()
        _used_nonces.clear()
