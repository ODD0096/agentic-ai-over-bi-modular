"""Build the :class:`ServerContext` from what the private gateway forwards, failing closed.

The user id comes from the gateway header (``auto_ontology.server.identity``); the tenant from the server's own
user→tenant mapping (``tenancy.for_user``). Nothing in a request body is consulted. Admin is the frontend role
``admin`` (``users.postgres_dal.is_admin``) and in the harness it only ever applies inside the caller's own tenant —
every query is tenant-filtered first.
"""

from __future__ import annotations

import dataclasses
from typing import Callable, get_args

from fastapi import Request

from auto_ontology.harness import intent
from auto_ontology.harness.contracts import Invocation, InvocationOrigin, ServerContext


class IdentityError(Exception):
    """No usable identity: the caller gets ``denied``."""


def _default_admin_check(user_id: str) -> bool:
    from auto_ontology.server.users.postgres_dal import is_admin  # noqa: PLC0415

    try:
        return bool(is_admin(user_id))
    except Exception:  # noqa: BLE001 — unknown ⇒ not admin (fail closed)
        return False


def _default_tenant_lookup(user_id: str):  # noqa: ANN202 — returns tenancy.Tenant | None
    from auto_ontology.server import tenancy  # noqa: PLC0415

    # for_user caches for 30 s (also a cached "no tenant"); the harness reads the assignment fresh every call so a
    # removed or moved user loses access at once (Gate D0 review, security P1-2).
    tenancy.invalidate(user_id)
    return tenancy.for_user(user_id)


def context_for_user(
    user_id: str | None,
    *,
    conversation_id: str | None = None,
    tenant_lookup: Callable[[str], object] | None = None,
    admin_check: Callable[[str], bool] | None = None,
) -> ServerContext:
    uid = (user_id or "").strip()
    if not uid:
        raise IdentityError("no authenticated user")
    tenant = (tenant_lookup or _default_tenant_lookup)(uid)
    if tenant is None:
        raise IdentityError("user is not assigned to an organisation")
    databases = tuple(d for d in tenant.databases() if d)
    if not databases:
        raise IdentityError("organisation has no database")
    return ServerContext(
        user_id=uid,
        tenant_id=tenant.tenant_id,
        tenant=tenant,
        databases=databases,
        is_tenant_admin=(admin_check or _default_admin_check)(uid),
        conversation_id=conversation_id,
    )


def context_from_request(
    request: Request, *, conversation_id: str | None = None
) -> ServerContext:
    from auto_ontology.server.identity import resolve_internal_user  # noqa: PLC0415

    try:
        uid = resolve_internal_user(request, required=False)
    except Exception as exc:  # noqa: BLE001
        raise IdentityError("no authenticated user") from exc
    return context_for_user(uid, conversation_id=conversation_id)


def chat_turn_context(
    ctx: ServerContext,
    *,
    turn_id: str,
    message: str,
    marked_as_data_question: bool = False,
    started_at: float | None = None,
    follow_up: bool = False,
) -> ServerContext:
    """The context for one chat message the signed-in user just sent (ADR-14).

    The only place a ``user_chat_turn`` invocation is built, and only :meth:`Gateway.open_turn` calls it (it records
    the turn; a context built here without that record is refused). The message is the text the user typed in the
    composer, exactly as the authenticated request carried it — never text an agent or a UI feature wrote, never a
    stored or replayed message. ``marked_as_data_question`` is the user's own explicit choice in the UI; otherwise the message
    is classified by :func:`auto_ontology.harness.intent.classify`. The text itself is not kept.
    """
    tid = (turn_id or "").strip()
    if not tid:
        raise IdentityError("a chat turn needs an id")
    if marked_as_data_question:
        data_q, basis = True, "explicit"
    elif follow_up:
        # a short follow-up to the person's previous data answer in the same conversation (decided by the chat route)
        data_q, basis = True, "follow_up"
    else:
        # the same decision the chat route made: the organisation's own vocabulary (spec 1.1)
        data_q = intent.classify_for(message, ctx.tenant).data_question
        basis = "classified" if data_q else "none"
    return dataclasses.replace(
        ctx,
        invocation=Invocation(
            origin="user_chat_turn",
            turn_id=tid,
            initiated_by=ctx.user_id,
            data_question=data_q,
            basis=basis,
            **({} if started_at is None else {"started_at": started_at}),
        ),
    )


def machine_context(ctx: ServerContext, origin: InvocationOrigin) -> ServerContext:
    """The context for a call no person just asked for: proactive, background, scheduled, tile, refresh, pipeline."""
    if origin == "user_chat_turn" or origin not in get_args(InvocationOrigin):
        raise ValueError(f"not a machine origin: {origin!r}")
    return dataclasses.replace(ctx, invocation=Invocation(origin=origin))
