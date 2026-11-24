# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Read identities forwarded by the private Next.js gateway, and verify that the gateway sent them.

Lives at the top of ``auto_ontology.server`` rather than under ``chat``, where it started:
the header is a property of the gateway every router sits behind, and chat was
only the first feature to need a caller's name. Tags read it too, to record who
created and last renamed one.

The signed identity (security review of 9 Nov 2026, P0)
-------------------------------------------------------
The gateway names the caller in ``x-auto-ontology-user-id`` (and, on some routes, whether the frontend considers
them an administrator in ``x-ecl-admin``). Those headers are only believed when the gateway also sends

  - ``x-auto-ontology-identity-ts``:  unix seconds when it signed, and
  - ``x-auto-ontology-identity-sig``: hex HMAC-SHA256 with ``INTERNAL_IDENTITY_SECRET`` over
    ``"v1\\n<user id>\\n<ts>\\n<x-ecl-admin value or empty>"``.

:class:`IdentityMiddleware` checks this ONCE, for every HTTP and WebSocket request, before any route runs: a request
that carries an identity header with a missing, wrong, stale (more than ``MAX_SKEW_SECONDS`` either way) or
another user's signature is answered 401 and never reaches a route. So the many places that read the header
(``request.headers.get(USER_HEADER)``) can keep reading it: what reaches them is verified.

Every request names a person (review of 11 Nov 2026, S5; roadmap spec 0.4): a request with no identity at all is
answered 401 too, except on the paths in :data:`PUBLIC_PATHS` (container health checks and the API description)
and CORS preflights. Scripts and tests sign with :func:`signed_headers`.

Fail closed: without a secret of at least ``MIN_SECRET_LENGTH`` characters every identity is refused, and
:func:`install` logs an error at startup. The secret is shared with the frontend (server-only there, never
``NEXT_PUBLIC_``) and nothing else.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import time
from typing import Any, Mapping

from fastapi import HTTPException, Request

logger = logging.getLogger(__name__)

INTERNAL_USER_HEADER = "x-auto-ontology-user-id"
INTERNAL_ADMIN_HEADER = "x-ecl-admin"
INTERNAL_TS_HEADER = "x-auto-ontology-identity-ts"
INTERNAL_SIG_HEADER = "x-auto-ontology-identity-sig"
SECRET_ENV = "INTERNAL_IDENTITY_SECRET"
SIGNATURE_VERSION = "v1"
MAX_SKEW_SECONDS = 60
MIN_SECRET_LENGTH = 32

_SIGNED = (INTERNAL_USER_HEADER, INTERNAL_ADMIN_HEADER, INTERNAL_TS_HEADER, INTERNAL_SIG_HEADER)

#: The only paths that answer without a person (exact, or the prefix followed by ``/``): the container health checks
#: and the API description, which names routes and holds no data. Everything else needs a signed identity.
#: The voice gateway and bridge authenticate themselves (a one-use session grant; the speech server's key) because a
#: browser WebSocket and the speech server cannot sign (auto_ontology/server/voice).
PUBLIC_PATHS: tuple[str, ...] = (
    "/api/health", "/openapi.json", "/docs", "/redoc", "/api/voice/realtime", "/api/voice/bridge",
)


def is_public_path(path: str) -> bool:
    return any(path == p or path.startswith(p + "/") for p in PUBLIC_PATHS)


class IdentityRejected(Exception):
    """The forwarded identity is not believed."""


def _secret() -> bytes | None:
    s = os.environ.get(SECRET_ENV) or ""
    return s.encode("utf-8") if len(s) >= MIN_SECRET_LENGTH else None


def secret_configured() -> bool:
    return _secret() is not None


def signature(user_id: str, ts: int | str, admin: str, secret: bytes) -> str:
    message = f"{SIGNATURE_VERSION}\n{user_id}\n{ts}\n{admin}".encode("utf-8")
    return hmac.new(secret, message, hashlib.sha256).hexdigest()


def signed_headers(user_id: str, *, admin: bool | None = None, now: float | None = None) -> dict[str, str]:
    """The headers an in-repo caller (scripts, tests) sends to name a user: the same contract as the frontend's
    ``buildInternalIdentityHeaders``. Raises when the secret is not configured."""
    secret = _secret()
    if secret is None:
        raise IdentityRejected(f"{SECRET_ENV} is not configured (at least {MIN_SECRET_LENGTH} characters)")
    ts = str(int(now if now is not None else time.time()))
    out = {INTERNAL_USER_HEADER: user_id, INTERNAL_TS_HEADER: ts}
    admin_value = ""
    if admin is not None:
        admin_value = "1" if admin else "0"
        out[INTERNAL_ADMIN_HEADER] = admin_value
    out[INTERNAL_SIG_HEADER] = signature(user_id, ts, admin_value, secret)
    return out


def verify(headers: Mapping[str, list[str]], *, now: float | None = None) -> None:
    """Raise :class:`IdentityRejected` unless the identity headers are absent or correctly signed.

    ``headers`` maps a lower-case header name to every value it was sent with: a header sent twice is refused, so a
    second, unsigned identity cannot ride along behind a signed one.
    """
    for name in _SIGNED:
        if len(headers.get(name, [])) > 1:
            raise IdentityRejected(f"{name} sent more than once")
    user = (headers.get(INTERNAL_USER_HEADER) or [None])[0]
    admin = (headers.get(INTERNAL_ADMIN_HEADER) or [None])[0]
    if user is None and admin is None:
        return  # no identity claimed: the route decides whether it needs one
    if not user or not user.strip():
        raise IdentityRejected("an identity claim without a user")
    secret = _secret()
    if secret is None:
        raise IdentityRejected("identity signing is not configured")
    ts_raw = (headers.get(INTERNAL_TS_HEADER) or [""])[0]
    sig = (headers.get(INTERNAL_SIG_HEADER) or [""])[0]
    if not ts_raw or not sig:
        raise IdentityRejected("unsigned identity")
    try:
        ts = int(ts_raw)
    except ValueError as exc:
        raise IdentityRejected("bad identity timestamp") from exc
    if str(ts) != ts_raw:
        raise IdentityRejected("bad identity timestamp")
    if abs((now if now is not None else time.time()) - ts) > MAX_SKEW_SECONDS:
        raise IdentityRejected("stale identity")
    expected = signature(user, ts_raw, admin or "", secret)
    if not hmac.compare_digest(expected.encode("ascii"), sig.strip().lower().encode("ascii", "replace")):
        raise IdentityRejected("bad identity signature")


def _scope_headers(scope: Mapping[str, Any]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for k, v in scope.get("headers") or []:
        name = k.decode("latin-1").lower()
        if name in _SIGNED:
            out.setdefault(name, []).append(v.decode("latin-1"))
    return out


class IdentityMiddleware:
    """Pure ASGI: verify the forwarded identity before any route (or other middleware's route logic) runs."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope.get("type") not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        try:
            headers = _scope_headers(scope)
            verify(headers)
            if (not headers.get(INTERNAL_USER_HEADER) and scope.get("method") != "OPTIONS"
                    and not is_public_path(scope.get("path") or "")):
                raise IdentityRejected("no identity")
        except IdentityRejected as exc:
            logger.warning("Refused a forwarded identity on %s: %s", scope.get("path"), exc)
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
                return
            detail = "Sign in first." if str(exc) == "no identity" else "Invalid internal identity"
            body = json.dumps({"detail": detail}).encode("utf-8")
            await send({"type": "http.response.start", "status": 401,
                        "headers": [(b"content-type", b"application/json"),
                                    (b"content-length", str(len(body)).encode("ascii"))]})
            await send({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send)


def install(app: Any) -> None:
    """Put the identity check in front of every route of ``app``. Logs an error when it will refuse everyone."""
    if not secret_configured():
        logger.error(
            "%s is not set (or shorter than %d characters): every request that names a user will be refused "
            "with 401. Set the same secret on the frontend and the backend.", SECRET_ENV, MIN_SECRET_LENGTH,
        )
    app.add_middleware(IdentityMiddleware)


def resolve_internal_user(request: Request, *, required: bool) -> str | None:
    """Return the Auto Ontology user id supplied by the private gateway.

    The header has already been verified by :class:`IdentityMiddleware` (see the module docstring). Direct callers
    that do not use conversation persistence may omit it.
    """

    user_id = (request.headers.get(INTERNAL_USER_HEADER) or "").strip()
    if user_id:
        return user_id

    if required:
        raise HTTPException(
            status_code=401, detail="Authenticated conversation required"
        )
    return None


__all__ = [
    "PUBLIC_PATHS",
    "INTERNAL_ADMIN_HEADER",
    "INTERNAL_SIG_HEADER",
    "INTERNAL_TS_HEADER",
    "INTERNAL_USER_HEADER",
    "IdentityMiddleware",
    "IdentityRejected",
    "install",
    "is_public_path",
    "resolve_internal_user",
    "signed_headers",
    "verify",
]
