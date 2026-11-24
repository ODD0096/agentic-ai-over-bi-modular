"""The governed Capability Gateway: the only way the harness runs a capability.

Order of checks for every call (each failure is a typed status, never an exception to the caller):

1. identity — a :class:`ServerContext` built on the server; none ⇒ ``denied``;
2. lookup — unknown id ⇒ ``not_available``; not set up for this tenant ⇒ ``not_configured``;
3. policy — authority ``read`` runs; ``propose`` needs an idempotency key; nothing else can even be registered;
   a capability marked ``chat_data_turn_only`` (text-to-SQL, ADR-14) runs only inside a chat turn the gateway itself
   opened for a message the signed-in user sent about the data, until the turn is closed (or ``turn_ttl_s`` passes),
   at most ``max_calls_per_turn`` times ⇒ ``denied`` otherwise (checked before availability; the budget is taken
   after input validation);
4. input — validated against the capability's strict model (unknown fields, including any tenant/user/database
   field, are rejected) ⇒ ``failed``;
5. bounds — at most ``max_concurrent_per_tenant`` running calls per tenant (else ``blocked``) and a per-capability
   timeout (``timeout``). A timed-out call frees its slot at once (spec 2.1); the slot is a lease, so a process that
   dies holding one cannot keep it beyond ``timeout_s`` plus a margin;
6. output — validated against the capability's output model ⇒ ``failed`` on mismatch;
7. record — one :class:`RunEvent` per step and one call record (hashes and refs only, see ``store.record_call``).

Turns, their call budgets, the slots and propose idempotency live in a :class:`~auto_ontology.harness.state.GatewayState`:
in memory by default, in Postgres in the running app (``runtime.gateway``), so every process and server shares them.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from typing import Any, Callable

from pydantic import BaseModel, ValidationError

from auto_ontology.harness.state import GatewayState, MemoryState
from auto_ontology.harness.verify import EvidenceRegistry
from auto_ontology.harness.contracts import (
    RESERVED_INPUT_FIELDS,
    Authority,
    CapabilityInfo,
    CapabilityResult,
    EvidenceRef,
    PolicyDecision,
    RunEvent,
    ServerContext,
    Status,
    StrictInput,
    new_id,
)

logger = logging.getLogger(__name__)

Handler = Callable[[ServerContext, Any], tuple[BaseModel, list[EvidenceRef]]]
Availability = Callable[
    [ServerContext], str | None
]  # None = available; text = why not configured


class CapabilityError(Exception):
    """Raised by a handler for an expected refusal; ``status`` says which (default ``failed``)."""

    def __init__(self, message: str, status: Status = "failed") -> None:
        super().__init__(message)
        self.status: Status = status


@dataclass(frozen=True)
class CapabilitySpec:
    id: str
    version: str
    authority: Authority
    description: str
    input_model: type[StrictInput]
    output_model: type[BaseModel]
    handler: Handler
    timeout_s: float = 30.0
    availability: Availability | None = None
    # ADR-14 (product owner, 9 Nov 2026): only when the user sends a chat prompt about the database.
    chat_data_turn_only: bool = False


# Capabilities that turn text into SQL or run SQL: registering one without chat_data_turn_only is a programming error
# (ADR-14), so a later capability cannot quietly skip the product owner's rule. Matched on any id segment, any case.
_SQL_LIKE = re.compile(
    r"(?:^|[._-])(?:sql|text_?to_?sql|query|queries|warehouse|select)(?:[._-]|$)"
)


def looks_like_sql(capability_id: str) -> bool:
    return bool(_SQL_LIKE.search(capability_id.casefold()))


def _hash(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, default=str).encode()
    return hashlib.sha256(raw).hexdigest()[:32]


class Gateway:
    def __init__(
        self,
        *,
        max_concurrent_per_tenant: int = 4,
        recorder: Callable[[ServerContext | None, CapabilityResult, str], None]
        | None = None,
        event_sink: Callable[[RunEvent], None] | None = None,
        max_workers: int = 32,
        allow_propose: bool = False,
        max_calls_per_turn: int = 8,
        turn_ttl_s: float = 900.0,
        max_open_turns_per_user: int = 4,
        org_switch: Callable[[str, str], bool] | None = None,
        clock: Callable[[], float] = time.time,
        state: GatewayState | None = None,
    ) -> None:
        # Slice 1 runs read capabilities only (ADR-02). Propose needs durable idempotency (in-flight markers that
        # survive a timeout and a restart), which comes with the P2 checkpointer; until then it cannot be registered.
        self._allow_propose = allow_propose
        self._specs: dict[str, CapabilitySpec] = {}
        self._max_per_tenant = max_concurrent_per_tenant
        self._state: GatewayState = state if state is not None else MemoryState()
        self._pool = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="harness-cap"
        )
        self._recorder = recorder
        self._event_sink = event_sink
        # Chat-turn budget for chat_data_turn_only capabilities: at most this many calls per (tenant, user, turn).
        self._max_per_turn = max_calls_per_turn
        self._turn_ttl_s = turn_ttl_s
        self._clock = clock
        self._max_open_per_user = max_open_turns_per_user
        # Admin → Tools: (tenant, capability) -> allowed for the organisation (None: no switch, e.g. in tests)
        self._org_switch = org_switch
        # Each completed result, kept per run for the Finance Verification Gate (ADR-15): a claim can only cite what
        # the server itself produced in the same run.
        self.evidence = EvidenceRegistry()

    # ------------------------------------------------------------------ registry

    def register(self, spec: CapabilitySpec) -> None:
        if spec.authority not in ("read", "propose"):
            raise ValueError(
                f"capability {spec.id}: authority {spec.authority!r} is not allowed"
            )
        if spec.authority == "propose" and not self._allow_propose:
            raise ValueError(
                f"capability {spec.id}: propose capabilities are not enabled in this gateway"
            )
        if not issubclass(spec.input_model, StrictInput):
            raise ValueError(
                f"capability {spec.id}: input model must extend StrictInput"
            )
        reserved = RESERVED_INPUT_FIELDS & set(spec.input_model.model_fields)
        if reserved:
            raise ValueError(
                f"capability {spec.id}: input declares server-owned fields {sorted(reserved)}"
            )
        if looks_like_sql(spec.id) and not spec.chat_data_turn_only:
            raise ValueError(
                f"capability {spec.id}: SQL capabilities must be chat_data_turn_only (ADR-14)"
            )
        if spec.id in self._specs:
            raise ValueError(f"capability {spec.id} is already registered")
        self._specs[spec.id] = spec

    def get(self, capability_id: str) -> CapabilitySpec | None:
        return self._specs.get(capability_id)

    def describe(self, ctx: ServerContext) -> list[CapabilityInfo]:
        out = []
        for spec in self._specs.values():
            why = (
                self._org_refusal(spec, ctx)
                or self._turn_refusal(spec, ctx)
                or self._availability(spec, ctx)
            )
            out.append(
                CapabilityInfo(
                    id=spec.id,
                    version=spec.version,
                    authority=spec.authority,
                    description=spec.description,
                    timeout_s=spec.timeout_s,
                    input_schema=spec.input_model.model_json_schema(),
                    available=why is None,
                    availability_reason=why or "",
                )
            )
        return out

    def specs(self) -> list[CapabilitySpec]:
        """The registered capabilities, in registration order (Admin → Tools reads them)."""
        return list(self._specs.values())

    @property
    def limits(self) -> dict[str, int]:
        return {
            "calls_per_chat_turn": self._max_per_turn,
            "chat_turn_minutes": int(self._turn_ttl_s // 60),
            "concurrent_per_organisation": self._max_per_tenant,
        }

    def running(self, tenant_id: str) -> int:
        """Calls of the organisation running now, on every server that shares this gateway's state."""
        return self._state.running(tenant_id)

    def org_allows(self, tenant_id: str, capability_id: str) -> bool:
        """Whether the organisation's Admin → Tools switch allows the capability (True when there is no switch)."""
        return self._org_switch is None or bool(
            self._org_switch(tenant_id, capability_id)
        )

    # ------------------------------------------------------------------ invoke

    @staticmethod
    def _availability(spec: CapabilitySpec, ctx: ServerContext) -> str | None:
        if spec.availability is None:
            return None
        try:
            return spec.availability(ctx)
        except Exception:  # noqa: BLE001 — an availability check that fails means "not available", never a 500
            logger.warning("availability check of %s failed", spec.id, exc_info=True)
            return "availability could not be checked"

    # ------------------------------------------------------------------ chat turns (ADR-14)

    def open_turn(
        self,
        ctx: ServerContext,
        *,
        message: str,
        marked_as_data_question: bool = False,
        follow_up: bool = False,
    ) -> ServerContext:
        """Open a chat turn for the message the signed-in user just sent; the gateway's record is the truth.

        Called only by the server's chat entry point, with the message as the user typed it in the composer (ADR-14).
        The turn id is generated here; a context copied or edited later cannot widen what the gateway recorded.
        """
        from auto_ontology.harness.identity import chat_turn_context  # noqa: PLC0415

        turn = chat_turn_context(
            ctx,
            turn_id=new_id(),
            message=message,
            marked_as_data_question=marked_as_data_question,
            started_at=self._clock(),
            follow_up=follow_up,
        )
        key = (ctx.tenant_id, ctx.user_id, turn.invocation.turn_id or "")
        # A new message ends the user's earlier turn in the same conversation, and a user has at most
        # ``max_open_turns_per_user`` open turns: the oldest is closed first.
        self._state.put_turn(
            key,
            turn.invocation,
            ctx.conversation_id,
            ttl_s=self._turn_ttl_s,
            max_open_per_user=self._max_open_per_user,
        )
        return turn

    @property
    def turn_limits(self) -> tuple[int, int]:
        """(calls per turn, seconds a turn stays open)."""
        return self._max_per_turn, int(self._turn_ttl_s)

    def resume_turn(self, ctx: ServerContext, turn_id: str | None) -> ServerContext:
        """The context for a later call in a turn this gateway opened for this same user and tenant.

        Only the turn id comes from the caller; the invocation is the gateway's own record. An unknown, closed or
        another user's turn id gives the plain context back (a ``direct_api`` call, refused by chat-only capabilities).
        """
        tid = (turn_id or "").strip()
        if not tid:
            return ctx
        rec = self._state.get_turn((ctx.tenant_id, ctx.user_id, tid))
        if rec is None:
            return ctx
        return dataclasses.replace(
            ctx, invocation=rec.invocation, conversation_id=rec.conversation_id
        )

    def close_turn(self, ctx: ServerContext) -> bool:
        """End the turn when the answer has been sent: later calls with this context are machine calls."""
        return self._state.drop_turn(
            (ctx.tenant_id, ctx.user_id, ctx.invocation.turn_id or "")
        )

    def _org_refusal(self, spec: CapabilitySpec, ctx: ServerContext) -> str | None:
        """Why the organisation does not allow this capability (Admin → Tools), or None.

        The switch can only take a capability away: switched on, every other rule (ADR-14 chat-only SQL, flags, ACL)
        still applies. An unreadable setting refuses (fail closed)."""
        if self._org_switch is None:
            return None
        try:
            on = self._org_switch(ctx.tenant_id, spec.id)
        except Exception:  # noqa: BLE001
            logger.warning(
                "organisation switch of %s unreadable", spec.id, exc_info=True
            )
            return f"{spec.id}: the organisation's setting could not be read"
        return (
            None
            if on
            else f"{spec.id} is switched off for your organisation (Admin → Tools)"
        )

    def _turn_refusal(self, spec: CapabilitySpec, ctx: ServerContext) -> str | None:
        """Why a chat_data_turn_only capability may not run for this context (None = it may)."""
        if not spec.chat_data_turn_only:
            return None
        inv = ctx.invocation
        if inv.origin != "user_chat_turn":
            return (
                f"{spec.id} runs only for a chat message the user sent about the data "
                f"(this call: {inv.origin})"
            )
        rec = self._state.get_turn((ctx.tenant_id, ctx.user_id, inv.turn_id or ""))
        if rec is None:
            return f"{spec.id}: no open chat turn of this user (ended, or not opened by the server)"
        opened, used = rec.invocation, rec.calls_used
        if not opened.data_question:
            return f"{spec.id}: the user's message is not a question about the data"
        if self._clock() - opened.started_at > self._turn_ttl_s:
            return f"{spec.id}: the chat turn has ended"
        if used >= self._max_per_turn:
            return f"{spec.id}: at most {self._max_per_turn} calls per chat turn"
        return None

    def _take_turn_call(self, ctx: ServerContext) -> bool:
        return self._state.take_turn_call(
            (ctx.tenant_id, ctx.user_id, ctx.invocation.turn_id or ""),
            self._max_per_turn,
        )

    def _emit(
        self,
        result: CapabilityResult,
        seq: int,
        kind: str,
        status: Status | None,
        detail: str = "",
    ) -> None:
        if self._event_sink is None:
            return
        try:
            self._event_sink(
                RunEvent(
                    execution_id=result.execution_id,
                    trace_id=result.trace_id,
                    seq=seq,
                    kind=kind,  # type: ignore[arg-type]
                    capability_id=result.capability_id,
                    status=status,
                    detail=detail[:200],
                )
            )
        except Exception:  # noqa: BLE001 — an event sink must never break a call
            logger.debug("harness event sink failed", exc_info=True)

    def invoke(
        self,
        ctx: ServerContext | None,
        capability_id: str,
        raw_input: dict[str, Any] | None,
        *,
        idempotency_key: str | None = None,
        executor: Handler | None = None,
    ) -> CapabilityResult:
        """Run one capability call through every check above.

        ``executor``: for a ``chat_data_turn_only`` capability only, the caller's own way to run the checked input
        (the chat agent's connector, spec 2.1) in place of the registered handler; every policy, budget, slot,
        timeout, output and record step still applies.
        """
        started = time.perf_counter()
        spec = self._specs.get(capability_id)
        result = CapabilityResult(
            execution_id=new_id(),
            trace_id=ctx.trace_id if ctx else new_id(),
            conversation_id=ctx.conversation_id if ctx else None,
            capability_id=capability_id,
            capability_version=spec.version if spec else None,
            status="failed",
            policy=PolicyDecision(allowed=False, reason="not evaluated"),
        )
        input_hash = _hash(raw_input or {})
        self._emit(result, 0, "requested", None)

        def finish(
            status: Status,
            reason: str,
            *,
            error: str | None = None,
            allowed: bool = False,
        ) -> CapabilityResult:
            result.status = status
            result.error = error
            if not result.policy.allowed or not allowed:
                result.policy = PolicyDecision(
                    allowed=allowed,
                    reason=reason,
                    authority=spec.authority if spec else None,
                )
            result.duration_ms = int((time.perf_counter() - started) * 1000)
            self._emit(result, 3, "finished", status, error or reason)
            if self._recorder is not None:
                try:
                    self._recorder(ctx, result, input_hash)
                except Exception:  # noqa: BLE001 — logged; the call result stands
                    logger.exception(
                        "harness call record failed for %s", result.execution_id
                    )
            return result

        if ctx is None:
            return finish("denied", "no authenticated user or organisation")
        if spec is None:
            return finish("not_available", "no such capability")
        if executor is not None and not spec.chat_data_turn_only:
            return finish("denied", f"{spec.id}: no caller-supplied executor allowed")
        why = self._org_refusal(
            spec, ctx
        )  # an administrator switched it off: refused, whatever else holds
        if why:
            return finish("denied", why)
        why = self._turn_refusal(
            spec, ctx
        )  # before availability: a refused call touches nothing
        if why:
            return finish("denied", why)
        why = self._availability(spec, ctx)
        if why:
            return finish("not_configured", why)
        if spec.authority == "propose" and not idempotency_key:
            return finish("denied", "a propose capability needs an idempotency key")
        if spec.authority == "read" and idempotency_key:
            # A read is always re-run and re-authorized; replaying a cached read would bypass revocation.
            return finish(
                "failed",
                "idempotency keys are for propose capabilities only",
                error="unexpected idempotency key",
            )

        try:
            parsed = spec.input_model.model_validate(raw_input or {})
        except ValidationError as exc:
            fields = sorted(
                {".".join(str(p) for p in e["loc"]) or "input" for e in exc.errors()}
            )
            return finish(
                "failed", "input rejected", error=f"invalid input: {', '.join(fields)}"
            )

        if spec.chat_data_turn_only and not self._take_turn_call(ctx):
            return finish(
                "denied",
                f"{spec.id}: at most {self._max_per_turn} calls per chat turn",
            )
        result.policy = PolicyDecision(
            allowed=True,
            reason=f"authority {spec.authority} allowed",
            authority=spec.authority,
        )
        self._emit(result, 1, "policy", None, result.policy.reason)

        if idempotency_key:
            key = (ctx.tenant_id, ctx.user_id, spec.id, idempotency_key)
            claim, first_hash, first = self._state.idem_claim(
                key, input_hash, spec.timeout_s + 60
            )
            if claim == "running":
                return finish(
                    "blocked", "the same request is still running", allowed=True
                )
            if claim == "done":
                if first_hash != input_hash:
                    return finish(
                        "failed",
                        "idempotency key reused with different input",
                        error="idempotency key conflict",
                    )
                previous = CapabilityResult.model_validate(first)
                result.output = previous.output
                result.evidence_refs = list(previous.evidence_refs)
                result.idempotent_replay = True
                result.policy = PolicyDecision(
                    allowed=True,
                    reason=f"replay of {previous.execution_id}",
                    authority=spec.authority,
                )
                return finish(
                    "completed", f"replay of {previous.execution_id}", allowed=True
                )
            try:
                outcome = self._run(ctx, spec, parsed, result, finish, executor)
            except BaseException:
                self._state.idem_abandon(key)
                raise
            if outcome.status == "completed":
                self._state.idem_finish(key, outcome.model_dump(mode="json"))
            else:
                self._state.idem_abandon(key)
            return outcome
        outcome = self._run(ctx, spec, parsed, result, finish, executor)
        if outcome.status == "completed":
            try:
                self.evidence.sink(ctx, outcome, parsed)
            except Exception:  # noqa: BLE001 — losing evidence only makes a later verification unverified
                logger.warning("evidence sink failed for %s", outcome.execution_id)
        return outcome

    def _run(
        self,
        ctx: ServerContext,
        spec: CapabilitySpec,
        parsed: Any,
        result: CapabilityResult,
        finish: Callable[..., CapabilityResult],
        executor: Handler | None = None,
    ) -> CapabilityResult:
        try:
            token = self._state.acquire_slot(
                ctx.tenant_id, self._max_per_tenant, spec.timeout_s + 60
            )
        except Exception:  # noqa: BLE001 — the shared state is down: refuse rather than run unbounded
            logger.warning("harness slot could not be taken", exc_info=True)
            return finish(
                "failed", "could not start", error="state unavailable", allowed=True
            )
        if token is None:
            return finish(
                "blocked",
                f"organisation concurrency limit ({self._max_per_tenant}) reached",
                allowed=True,
            )
        released = False

        def release() -> None:
            nonlocal released
            if released:
                return
            released = True
            try:
                self._state.release_slot(ctx.tenant_id, token)
            except Exception:  # noqa: BLE001 — the lease expires on its own
                logger.warning("harness slot release failed", exc_info=True)

        handler = executor or spec.handler

        def work() -> tuple[BaseModel, list[EvidenceRef]]:
            try:
                return handler(ctx, parsed)
            finally:
                release()

        self._emit(result, 2, "started", None)
        try:
            future = self._pool.submit(work)
        except Exception:  # noqa: BLE001 — e.g. the executor is shutting down
            release()
            return finish(
                "failed", "could not start", error="executor unavailable", allowed=True
            )
        try:
            output, evidence = future.result(timeout=spec.timeout_s)
        except FutureTimeout:
            release()  # spec 2.1: a timed-out call frees its slot
            return finish(
                "timeout",
                f"no result within {spec.timeout_s:g}s",
                error="timeout",
                allowed=True,
            )
        except CapabilityError as exc:
            return finish(
                exc.status,
                str(exc),
                error=str(exc),
                allowed=exc.status not in ("denied",),
            )
        except Exception as exc:  # noqa: BLE001 — classified, not leaked
            logger.warning(
                "capability %s failed: %s", spec.id, type(exc).__name__, exc_info=True
            )
            return finish(
                "failed",
                "capability error",
                error=f"{type(exc).__name__}",
                allowed=True,
            )

        try:
            checked = spec.output_model.model_validate(
                output.model_dump() if isinstance(output, BaseModel) else output
            )
        except ValidationError:
            return finish(
                "failed",
                "output rejected",
                error="output did not match the capability contract",
                allowed=True,
            )
        result.output = checked.model_dump(mode="json")
        result.evidence_refs = list(evidence)
        return finish("completed", result.policy.reason, allowed=True)
