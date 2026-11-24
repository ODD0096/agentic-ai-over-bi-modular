"""Shared execution contracts: who is asking (built on the server only), what a capability is, what it returns.

Nothing here is read from a request body except a capability's own validated input. Tenant, user, role and
database come from :class:`ServerContext`, which only :mod:`auto_ontology.harness.identity` builds.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Authority = Literal["read", "propose"]
Status = Literal[
    "completed",
    "failed",
    "denied",
    "needs_approval",
    "blocked",
    "not_available",
    "not_configured",
    "timeout",
]
EvidenceKind = Literal[
    "query_result",
    "semantic_definition",
    "document",
    "insufficient_evidence",
    "verification",
    # ADR-21 (Sidekick read tools)
    "metric_definition",
    "forecast_run",
    "scenario_preview",
    "memory",
    "external_web",
    # FF-V-04: a governed dashboard tile's rows (the variance contract)
    "dashboard_tile",
]

# Field names a capability input may never declare: identity and scope are the server's, not the caller's.
RESERVED_INPUT_FIELDS = frozenset(
    {
        "tenant",
        "tenant_id",
        "tenant_ref",
        "org",
        "organisation",
        "organization",
        "database",
        "database_name",
        "catalog_database",
        "user",
        "user_id",
        "actor",
        "actor_ref",
        "role",
        "roles",
        "is_admin",
        "principals",
        "permissions",
        "authority",
        "origin",
        "invocation",
        "invocation_origin",
        "turn_id",
        "data_question",
    }
)


def new_id() -> str:
    return uuid.uuid4().hex


# Where a call comes from. Only ``user_chat_turn`` is a person asking in chat; everything else is a machine path.
InvocationOrigin = Literal[
    "user_chat_turn",  # a message the signed-in user just sent in chat (built by identity.chat_turn_context only)
    "direct_api",  # POST /api/harness/v1/invoke and any caller that did not say otherwise (the default)
    "proactive",  # an agent acting without being asked
    "background",  # workers, queues, follow-ups after the turn ended
    "scheduled",  # cron / scheduled tasks
    "tile_analysis",  # dashboard tile or widget analyses
    "refresh",  # data or forecast refresh workers
    "agent_pipeline",  # another agent's or pipeline's internal step
]
DataQuestionBasis = Literal["none", "explicit", "classified", "follow_up"]


@dataclass(frozen=True)
class Invocation:
    """How this call was started. Built on the server; never read from a request body (ADR-14).

    ``data_question`` is the server's judgement of the user's own chat message (``basis``: the user marked the turn
    as a data question in the UI = ``explicit``, or ``harness.intent`` classified the text = ``classified``). An agent
    cannot set it: it is fixed when the turn arrives, before any model runs.
    """

    origin: InvocationOrigin = "direct_api"
    turn_id: str | None = None
    initiated_by: str | None = None
    data_question: bool = False
    basis: DataQuestionBasis = "none"
    started_at: float = field(default_factory=time.time)


@dataclass(frozen=True)
class ServerContext:
    """The caller as the server knows it. ``tenant`` is the :class:`auto_ontology.server.tenancy.Tenant`."""

    user_id: str
    tenant_id: str
    tenant: Any = field(repr=False, compare=False)
    databases: tuple[str, ...]
    is_tenant_admin: bool = False
    conversation_id: str | None = None
    trace_id: str = field(default_factory=new_id)
    invocation: Invocation = field(default_factory=Invocation)

    def principals(self) -> tuple[str, ...]:
        """ACL principals this caller holds, inside its own tenant only."""
        out = ["tenant:*", f"user:{self.user_id}"]
        if self.is_tenant_admin:
            out.append("role:admin")
        return tuple(out)


class StrictInput(BaseModel):
    """Base for capability inputs: unknown fields are an error, never silently dropped."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EvidenceRef(BaseModel):
    """A durable pointer to what supports an output: a reference, not a copy of the content."""

    model_config = ConfigDict(extra="forbid")

    kind: EvidenceKind
    ref: str
    source: str | None = None
    version: str | None = None
    anchor: str | None = None
    detail: dict[str, Any] = Field(default_factory=dict)


class PolicyDecision(BaseModel):
    allowed: bool
    reason: str
    authority: Authority | None = None


class CapabilityInfo(BaseModel):
    id: str
    version: str
    authority: Authority
    description: str
    timeout_s: float
    input_schema: dict[str, Any]
    available: bool
    availability_reason: str = ""


class CapabilityResult(BaseModel):
    execution_id: str
    trace_id: str
    conversation_id: str | None = None
    capability_id: str
    capability_version: str | None = None
    status: Status
    output: dict[str, Any] | None = None
    error: str | None = None
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    policy: PolicyDecision
    duration_ms: int = 0
    idempotent_replay: bool = False


class RunEvent(BaseModel):
    """One step of an execution, safe to log or stream: ids and statuses, never payloads."""

    execution_id: str
    trace_id: str
    seq: int
    kind: Literal["requested", "policy", "started", "finished"]
    capability_id: str
    status: Status | None = None
    detail: str = ""


class InvokeRequest(StrictInput):
    """Body of POST /api/harness/v1/invoke. (No conversation id: it is not verified against the caller yet — P2.)"""

    capability_id: str = Field(min_length=1, max_length=120)
    input: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=200)
    # A turn the server opened for this same user (POST /harness/v1/chat/turns). Only the id is taken from the body;
    # what the turn allows is the gateway's own record (ADR-14).
    turn_id: str | None = Field(default=None, min_length=8, max_length=64)


CHAT_ENTRY_HEADER = "x-harness-chat-entry"
"""Set to ``composer`` by the private Next.js gateway, only on the request it sends for a message the user typed in
the chat composer and pressed send on; it removes any copy a browser sent (same trust boundary as the user header)."""


class ChatTurnRequest(StrictInput):
    """Body of POST /api/harness/v1/chat/turns: the message exactly as the user typed it in the composer."""

    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = Field(default=None, min_length=1, max_length=120)
    # The user's own explicit choice in the UI ("this is a question about the data"); otherwise the text is classified.
    marked_as_data_question: bool = False


class ChatTurn(BaseModel):
    """An open chat turn. ``data_question`` says whether SQL may run in it; the text itself is not kept."""

    turn_id: str
    conversation_id: str | None
    data_question: bool
    basis: str
    max_calls: int
    expires_in_s: int
