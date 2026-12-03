"""Versioned harness API. Every route answers 404 unless FRONTIER_HARNESS_ENABLED=1.

The caller is the private Next.js gateway (identity header), like every other route. Tenant, user and role are
resolved on the server; a body field naming them is rejected by the capability's strict input model.
"""

from __future__ import annotations

import dataclasses
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, ValidationError

from auto_ontology.harness import flags
from auto_ontology.harness.contracts import (
    CHAT_ENTRY_HEADER,
    CapabilityInfo,
    CapabilityResult,
    ChatTurn,
    ChatTurnRequest,
    InvokeRequest,
    ServerContext,
)
from auto_ontology.harness.identity import IdentityError, context_from_request

router = APIRouter()


def _enabled() -> None:
    if not flags.harness_enabled():
        raise HTTPException(status_code=404, detail="Not Found")


async def _context(request: Request) -> ServerContext:
    try:
        return await run_in_threadpool(context_from_request, request)
    except IdentityError as exc:
        raise HTTPException(
            status_code=403, detail="denied: no organisation for this caller"
        ) from exc


@router.get(
    "/harness/v1/capabilities",
    response_model=list[CapabilityInfo],
    dependencies=[Depends(_enabled)],
)
async def list_capabilities(
    ctx: ServerContext = Depends(_context),
) -> list[CapabilityInfo]:
    """Capabilities the harness can run for the caller, with input schemas and availability."""
    from auto_ontology.harness.runtime import gateway  # noqa: PLC0415

    return gateway().describe(ctx)


@router.post(
    "/harness/v1/invoke",
    response_model=CapabilityResult,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {"schema": InvokeRequest.model_json_schema()}
            },
        }
    },
)
async def invoke(request: Request) -> CapabilityResult:
    """Run one capability through the governed gateway; the result carries status, evidence refs and policy."""
    from auto_ontology.harness.runtime import gateway  # noqa: PLC0415

    _enabled()  # before the body is read: with the flag off nothing about the API can be probed
    try:
        body = InvokeRequest.model_validate_json(await request.body())
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="invalid request body") from exc
    ctx = gateway().resume_turn(await _context(request), body.turn_id)
    return await run_in_threadpool(
        gateway().invoke,
        ctx,
        body.capability_id,
        body.input,
        idempotency_key=body.idempotency_key,
    )


@router.post(
    "/harness/v1/chat/turns",
    response_model=ChatTurn,
    status_code=201,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {"schema": ChatTurnRequest.model_json_schema()}
            },
        }
    },
)
async def open_chat_turn(request: Request) -> ChatTurn:
    """Open a turn for the message the user just sent from the chat composer (ADR-14).

    Only the composer may open a turn: the private gateway marks that request with ``x-harness-chat-entry: composer``.
    A prompt a UI feature, an agent or a schedule wrote is not sent here, and without the mark nothing opens. A new
    message ends the user's earlier turn in the same conversation.
    """
    from auto_ontology.harness.runtime import gateway  # noqa: PLC0415

    _enabled()
    if (request.headers.get(CHAT_ENTRY_HEADER) or "").strip().lower() != "composer":
        raise HTTPException(
            status_code=403,
            detail="a chat turn opens only for a message typed in the chat composer",
        )
    try:
        body = ChatTurnRequest.model_validate_json(await request.body())
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="invalid request body") from exc
    if not body.message.strip():
        raise HTTPException(status_code=422, detail="invalid request body")
    base = await _context(request)

    gw = gateway()
    turn = gw.open_turn(
        dataclasses.replace(base, conversation_id=body.conversation_id),
        message=body.message,
        marked_as_data_question=body.marked_as_data_question,
    )
    calls, ttl = gw.turn_limits
    inv = turn.invocation
    return ChatTurn(
        turn_id=inv.turn_id or "",
        conversation_id=body.conversation_id,
        data_question=inv.data_question,
        basis=inv.basis,
        max_calls=calls,
        expires_in_s=ttl,
    )


@router.delete(
    "/harness/v1/chat/turns/{turn_id}",
    status_code=204,
    dependencies=[Depends(_enabled)],
)
async def close_chat_turn(
    turn_id: str, ctx: ServerContext = Depends(_context)
) -> Response:
    """End the turn once the answer has been sent. Closing an unknown or another user's turn changes nothing."""
    from auto_ontology.harness.runtime import gateway  # noqa: PLC0415

    gw = gateway()
    gw.close_turn(gw.resume_turn(ctx, turn_id))
    return Response(status_code=204)


@router.get(
    "/harness/v1/knowledge/evidence/{chunk_id}",
    response_model=CapabilityResult,
    dependencies=[Depends(_enabled)],
)
async def evidence(
    chunk_id: str, ctx: ServerContext = Depends(_context)
) -> CapabilityResult:
    """Open one cited excerpt; access is checked again now, not taken from the earlier search."""
    from auto_ontology.harness.runtime import gateway  # noqa: PLC0415

    return await run_in_threadpool(
        gateway().invoke, ctx, "knowledge.fetch_evidence", {"chunk_id": chunk_id}
    )


@router.get(
    "/harness/v1/verifications/{verification_id}/labels",
    dependencies=[Depends(_enabled)],
)
async def verification_labels(
    verification_id: str, ctx: ServerContext = Depends(_context)
) -> dict:
    """The only labels a renderer may show for an answer: its stored state and each claim's status (ADR-15).

    Claims are keyed by their hashed id (``verify.claim_ref``). Unknown, or another user's: ``unverified``.
    """
    from auto_ontology.harness import answer_labels  # noqa: PLC0415

    return await run_in_threadpool(answer_labels.labels, ctx, verification_id)


# --------------------------------------------------------------------------- Sidekick (ADR-21)


class _SettingsIn(BaseModel):
    changes: dict[str, Any]
    reason: str


class _RunIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = Field(default=None, max_length=100)
    lang: str = Field(default="en", pattern="^(en|nl)$")


class _AnswerIn(BaseModel):
    answer: str | None = Field(default=None, min_length=1, max_length=1000)
    question_id: str | None = Field(default=None, pattern=r"^q_[0-9a-f]{16}$")
    proposal_id: str | None = Field(default=None, pattern=r"^pr_[0-9a-f]{32}$")
    keep: bool | None = None
    lang: str = Field(default="en", pattern="^(en|nl)$")


def _require_admin(ctx: ServerContext) -> None:
    if not ctx.is_tenant_admin:
        raise HTTPException(status_code=403, detail="Only an administrator of your organisation can change this.")


@router.get("/harness/v1/sidekick/plugins", dependencies=[Depends(_enabled)])
async def sidekick_plugins(ctx: ServerContext = Depends(_context)) -> dict:
    """Admin → Agents → Plugins: the outside systems the Chief of Staff and its team could work with, what each would let
    them read or draft, what connecting it needs, and its status for this organisation (connected only where the
    platform reaches it today; else requested or not connected). A request is the setting ``plugins.requested``."""
    from auto_ontology.harness.sidekick import plugins, settings  # noqa: PLC0415

    cfg = await run_in_threadpool(settings.values, ctx.tenant_id)
    return {"plugins": await run_in_threadpool(plugins.view, ctx.tenant_id, cfg)}


@router.get("/harness/v1/sidekick/settings", dependencies=[Depends(_enabled)])
async def sidekick_settings(lang: str = "en", ctx: ServerContext = Depends(_context)) -> dict:
    """Admin → Agents → Sidekick: every setting of the Sidekick and its tools, with its value for this organisation."""
    from auto_ontology.harness.sidekick import settings  # noqa: PLC0415

    return {"settings": await run_in_threadpool(settings.view, ctx.tenant_id, lang)}


@router.put("/harness/v1/sidekick/settings", dependencies=[Depends(_enabled)])
async def change_sidekick_settings(body: _SettingsIn, ctx: ServerContext = Depends(_context)) -> dict:
    """Change settings (administrator only, all or nothing, with a reason in the organisation's admin audit)."""
    from auto_ontology.harness.sidekick import settings  # noqa: PLC0415

    _require_admin(ctx)
    reason = " ".join(body.reason.split())
    if len(reason) < 5:
        raise HTTPException(status_code=422, detail="Give a reason (at least 5 characters).")
    try:
        await run_in_threadpool(settings.change, ctx.tenant_id, ctx.user_id, body.changes, reason[:500])
    except settings.SettingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"settings": await run_in_threadpool(settings.view, ctx.tenant_id)}


@router.post("/harness/v1/sidekick/runs", dependencies=[Depends(_enabled)])
async def sidekick_run(body: _RunIn, ctx: ServerContext = Depends(_context)) -> dict:
    """Start a Sidekick run for the person's own message: the answer, the steps, or the question it waits on."""
    from auto_ontology.harness.sidekick import agent  # noqa: PLC0415

    try:
        return await run_in_threadpool(
            lambda: agent.start(ctx.user_id, body.message, conversation_id=body.conversation_id, lang=body.lang)
        )
    except agent.RunError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/harness/v1/sidekick/runs/{thread_id}/answer", dependencies=[Depends(_enabled)])
async def sidekick_answer(thread_id: str, body: _AnswerIn, ctx: ServerContext = Depends(_context)) -> dict:
    """Answer the question a paused run of this person waits on, or keep / discard its draft; the run continues."""
    from auto_ontology.harness.sidekick import agent  # noqa: PLC0415

    if body.proposal_id is not None and body.keep is not None:
        answer: Any = {"proposal_id": body.proposal_id, "keep": body.keep}
    elif body.answer is not None:
        answer = body.answer
    else:
        raise HTTPException(status_code=422, detail="Give an answer, or a proposal_id with keep true or false.")
    try:
        return await run_in_threadpool(lambda: agent.resume(ctx.user_id, thread_id, answer, lang=body.lang,
                                                            question_id=body.question_id))
    except agent.RunError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/harness/v1/sidekick/team", dependencies=[Depends(_enabled)])
async def sidekick_team(ctx: ServerContext = Depends(_context)) -> dict:
    """Admin → Agents: the Chief of Staff and its team per module, with what each may do and read, model, runs, tokens,
    estimated cost and the people's feedback."""
    from auto_ontology.harness.sidekick import runtime, settings, team  # noqa: PLC0415

    cfg = await run_in_threadpool(settings.values, ctx.tenant_id)
    # what an agent's edit offers: the models, efforts and hosts (with their status for this organisation)
    modules = tuple(getattr(ctx.tenant, "modules", ()) or ())
    return {"agents": await run_in_threadpool(team.admin_view, ctx.tenant_id, cfg, modules),
            "runtime": runtime.options(cfg)}
