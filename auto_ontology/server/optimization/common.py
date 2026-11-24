"""Shared access, error and idempotency helpers of the optimization façade."""

from __future__ import annotations

from typing import Any, Callable

import psycopg
from fastapi import HTTPException

from auto_ontology.server.fpa import data
from auto_ontology.server.fpa import scope as sc

from . import flags, store


def err(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message, **extra})


def require_enabled(name: str = "v1") -> None:
    if not flags.enabled(name):
        env = flags.FLAGS[name][0]
        raise err(
            503,
            "NOT_ENABLED",
            f"Decision optimization ({name}) is switched off ({env}=0). Nothing was deleted; "
            "the legacy scenario services stay available.",
        )


def scope(
    tenant_id: str, user_id: str, perm: str = "fpa:optimization:read"
) -> sc.Scope:
    """The caller's FP&A scope with ``fpa:read`` and the optimization permission, or 403. Authority comes from the
    signed identity and the Work roles, never from the request body."""
    require_enabled()
    s = sc.require(tenant_id, user_id, "fpa:read")
    if perm not in s.perms:
        raise err(
            403,
            "ACCESS_DENIED",
            sc.denied(perm, "this optimization action"),
            permission=perm,
        )
    return s


def allowed_entities(tenant_id: str, s: sc.Scope) -> set[str] | None:
    """None = the whole group; else the legal entities seen in full (a business-unit-only scope has none)."""
    if s.all:
        return None
    return set(s.allowed_entities(data.hierarchy(tenant_id)))


def need_group(s: sc.Scope, what: str) -> None:
    if not s.all:
        raise err(
            403,
            "GROUP_SCOPE_REQUIRED",
            f"{what} uses group cash floors and the group facility: it needs a group-wide FP&A scope "
            "(P0 has no isolated entity problem).",
        )


def ccy(tenant_id: str) -> str:
    return sc.tenant_of(tenant_id).reporting_currency


def _replay(
    tenant_id: str, key: str, op: str, request_hash: str
) -> dict[str, Any] | None:
    if not key or len(key) < 8 or len(key) > 120:
        raise err(
            422,
            "IDEMPOTENCY_KEY_REQUIRED",
            "Give an idempotency_key of 8 to 120 characters.",
        )
    r = store.q(
        "SELECT * FROM fpa_opt_request WHERE tenant_id=%s AND idempotency_key=%s",
        (tenant_id, key),
        one=True,
    )
    if not r:
        return None
    if r["operation"] != op or r["request_hash"] != request_hash:
        raise err(
            409,
            "IDEMPOTENCY_CONFLICT",
            "This idempotency key was used for a different request: nothing was written.",
        )
    return {**r["response"], "replayed": True}


def remember(
    cur: Any,
    tenant_id: str,
    key: str,
    op: str,
    request_hash: str,
    actor: str,
    response: dict[str, Any],
) -> None:
    cur.execute(
        "INSERT INTO fpa_opt_request (tenant_id, idempotency_key, request_hash, operation, actor, response) "
        "VALUES (%s,%s,%s,%s,%s,%s)",
        (tenant_id, key, request_hash, op, actor, store.j(response)),
    )


def once(
    tenant_id: str,
    key: str,
    op: str,
    request_hash: str,
    fn: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    """Run ``fn`` once per idempotency key: a replay returns the first response; a concurrent duplicate that loses
    the race reads the winner's response (one logical run, no duplicate events)."""
    hit = _replay(tenant_id, key, op, request_hash)
    if hit:
        return hit
    try:
        return fn()
    except psycopg.errors.UniqueViolation:
        hit = _replay(tenant_id, key, op, request_hash)
        if hit:
            return hit
        raise
