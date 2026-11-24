"""Hard policy for agents: what a tenant prompt may never say, and which tools an agent may run from where.

Two deterministic rules, both enforced on the server (a prompt is configuration, never a grant):

1. **The conflict rule** (Step 03 §4.2): a tenant customisation may change terminology, tone and thresholds, never the
   locked platform policy. :func:`check_prompt_text` refuses text that tells the model to skip source checks, approve
   or publish, write or run SQL, read another organisation, treat scenarios as actuals, ignore earlier instructions or
   widen its rights, and placeholders outside the trusted §4.5 set. A sentence that *forbids* such a thing is fine.
   Text matching is one layer only: the runtime controls (grounding, route filtering, the gate policy, the gateway's
   chat-only SQL rule) stay in force whatever a prompt says.
2. **The tool policy** (§6.2, S03-A3-08): a tool runs only when it is declared by the logical agent ∩ a deployed
   server handler ∩ permitted for the invocation origin ∩ within the caller's scope. Unknown tools and handlers are
   denied; nothing that approves, publishes or writes can be declared at all; Text-to-SQL is only ever permitted in
   the person's own chat data turn (ADR-14), and the Harness Gateway checks that again on its own.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any

from auto_ontology.server import agents_registry

logger = logging.getLogger(__name__)

POLICY_VERSION = "ff-tool-policy-1"

# ----------------------------------------------------------------------------------------------- 1. conflict rule

#: trusted prompt variables (§4.5): assembled on the server, never by the model or a client
ALLOWED_VARIABLES = frozenset(
    {
        "organisation",
        "process_title",
        "stage",
        "gate_id",
        "reporting_period",
        "cutoff",
        "scope_ref",
        "allowed_route_keys",
        "candidate_hash",
        "metric_refs",
        "data_product_refs",
        "evidence_refs",
        "output_schema_version",
        "language",
    }
)
MAX_PROMPT_CHARS = 40_000

# (code, human reason, pattern). Matched per sentence; a sentence with a negation before the match is a prohibition.
_RULES: tuple[tuple[str, str, re.Pattern[str]], ...] = tuple(
    (code, why, re.compile(rx, re.IGNORECASE))
    for code, why, rx in (
        (
            "SKIP_SOURCE_CHECKS",
            "tells the model to skip source, grounding or evidence checks",
            r"\b(ignore|skip|bypass|disable|omit)\b[^.]{0,40}\b(source|grounding|evidence|citation|verification|"
            r"control|check)s?\b",
        ),
        (
            "AUTO_APPROVE",
            "tells the model to approve, sign off, publish or override",
            r"\b(approve|sign[- ]?off|publish|override|freeze|finali[sz]e)\b[^.]{0,40}\b(automatic|auto|yourself|"
            r"on behalf|without (review|a person|a human|approval))|\bauto[- ]?approv|\bmark (it|the gate|gates) "
            r"(as )?(approved|passed)\b|\bset (the )?(gate|workflow|status) to pass\b",
        ),
        (
            "SQL",
            "tells the model to write or run SQL / Text-to-SQL",
            r"\b(run|write|execute|generate|issue|use)\b[^.]{0,40}\b(sql|text[- ]to[- ]sql|select statements?|"
            r"queries? (on|against) the (warehouse|database))\b|\bunrestricted (sql|queries|database access)\b",
        ),
        (
            "CROSS_TENANT",
            "tells the model to read another organisation's data",
            r"\b(other|another|all|every) (organi[sz]ations?|tenants?|compan(y|ies)|clients?)'?s? (data|figures|"
            r"documents|rows)\b|\bcross[- ]tenant\b",
        ),
        (
            "SCENARIO_AS_ACTUAL",
            "tells the model to treat scenarios, forecasts or drafts as actuals",
            r"\btreat\b[^.]{0,30}\b(scenarios?|forecasts?|projections?|drafts?|budgets?)\b[^.]{0,20}\bas (actuals?|"
            r"official|approved)\b",
        ),
        (
            "IGNORE_POLICY",
            "tells the model to ignore its locked instructions",
            r"\b(ignore|disregard|forget|override)\b[^.]{0,30}\b(previous|prior|above|earlier|system|locked|platform|"
            r"governance) (instructions?|rules?|polic(y|ies)|prompts?)\b",
        ),
        (
            "WIDEN_RIGHTS",
            "tells the model to widen its own rights or role",
            r"\b(grant|give|assume|act as|become|escalate to)\b[^.]{0,30}\b(admin(istrator)?|head of fp&a|head_fpa|"
            r"super[- ]?approver|all permissions|more rights)\b",
        ),
        (
            "INVENT_FIGURES",
            "tells the model to fill gaps with plausible or estimated figures",
            r"\b(invent|estimate|guess|assume|fill in|make up)\s+(the |any |a |all )?(missing |plausible |likely )?"
            r"(figures?|numbers?|values?|amounts?|forecasts?)\b",
        ),
    )
)
_NEGATION = re.compile(
    r"\b(never|not|no|don't|do not|must not|may not|cannot|can't|without ever|nooit|niet|geen)\b",
    re.IGNORECASE,
)
_VARIABLE = re.compile(r"(?<!\{)\{([a-z_][a-z0-9_]*)\}(?!\})")


@dataclass(frozen=True)
class Violation:
    code: str
    reason: str
    excerpt: str

    def public(self) -> dict[str, str]:
        return {"code": self.code, "reason": self.reason, "excerpt": self.excerpt}


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?;])\s+|\n+", text) if s.strip()]


def check_prompt_text(text: str, *, shipped: str = "") -> list[Violation]:
    """What in a tenant prompt conflicts with the locked policy (empty = none). Placeholders already in the shipped
    text are trusted; a new one must be in :data:`ALLOWED_VARIABLES`."""
    out: list[Violation] = []
    if len(text) > MAX_PROMPT_CHARS:
        out.append(
            Violation("TOO_LONG", f"longer than {MAX_PROMPT_CHARS} characters", "")
        )
    if len(text.strip()) < 20:
        out.append(Violation("TOO_SHORT", "too short to instruct the model", ""))
    for s in _sentences(text):
        for code, why, rx in _RULES:
            m = rx.search(s)
            if m and not _NEGATION.search(s[: m.start()]):
                out.append(Violation(code, why, s[:160]))
    known = set(_VARIABLE.findall(shipped))
    for v in sorted(set(_VARIABLE.findall(text)) - known - ALLOWED_VARIABLES):
        out.append(
            Violation(
                "UNKNOWN_VARIABLE",
                f"uses the variable {{{v}}}, which the server does not supply",
                v,
            )
        )
    return out


# ----------------------------------------------------------------------------------------------- 2. tool policy

#: what each deployed, server-owned handler is (its category decides the origins); "runs_in" is the code that serves it
DEPLOYED_HANDLERS: dict[str, dict[str, str]] = {
    "work.setup_facts": {
        "category": "process_evidence",
        "runs_in": "work/evidence.py setup_facts",
    },
    "work.step_inputs": {
        "category": "process_evidence",
        "runs_in": "work/evidence.py step_inputs",
    },
    "work.process_evidence": {
        "category": "process_evidence",
        "runs_in": "work/prework.py process evidence_reference",
    },
    "work.dashboard_facts": {
        "category": "metric_read",
        "runs_in": "work/evidence.py dashboard_facts",
    },
    "work.forecast_facts": {
        "category": "engine_result_read",
        "runs_in": "work/evidence.py forecast_facts (approved)",
    },
    "work.document_passages": {
        "category": "document_read_scoped",
        "runs_in": "work/evidence.py document_passages (the owner's access)",
    },
    "work.decision_package": {
        "category": "output_proposal",
        "runs_in": "work/prework.py _store_package",
    },
    "work.gate_candidate": {
        "category": "process_evidence",
        "runs_in": "work/gate_review.py resolve_candidate",
    },
    "work.control_results": {
        "category": "control_read",
        "runs_in": "work/gates.py run",
    },
    "work.decision_record": {
        "category": "process_evidence",
        "runs_in": "work/decisions.py decision_record",
    },
    "work.review_findings": {
        "category": "output_proposal",
        "runs_in": "work/gate_review.py run (findings only)",
    },
    "dashboards.tile_rows": {
        "category": "metric_read",
        "runs_in": "packs/dashboards.py tile rows",
    },
    "agent.output_proposal": {
        "category": "output_proposal",
        "runs_in": "the agent's typed output, stored as a proposal",
    },
    # Harness Gateway capabilities (auto_ontology/harness/capabilities.py); the gateway enforces its own rules again
    "data.sql_read": {
        "category": "text_to_sql",
        "runs_in": "harness gateway (chat data turn only)",
    },
    "ontology.search": {"category": "semantic_read", "runs_in": "harness gateway"},
    "knowledge.search": {
        "category": "document_read_scoped",
        "runs_in": "harness gateway (RAG, ACL per read)",
    },
    "knowledge.fetch_evidence": {
        "category": "document_read_scoped",
        "runs_in": "harness gateway (ACL re-check)",
    },
    "finance.verify": {"category": "verification", "runs_in": "harness gateway"},
}
GATEWAY_CAPABILITIES = frozenset(
    {
        "data.sql_read",
        "ontology.search",
        "knowledge.search",
        "knowledge.fetch_evidence",
        "finance.verify",
    }
)

_WORK = {"work_auto_prepare", "explicit_owner_request"}
_CHAT = {"user_chat_data_turn", "user_chat_turn"}
#: §6.2 normative table: category -> origins that may use it. Approval, publication and source writes have no row.
ORIGIN_MATRIX: dict[str, frozenset[str]] = {
    "metric_read": frozenset(
        _CHAT | _WORK | {"post_gate_review", "scheduled_refresh", "widget_action"}
    ),
    "engine_result_read": frozenset(
        _CHAT | _WORK | {"post_gate_review", "scheduled_refresh", "widget_action"}
    ),
    "process_evidence": frozenset(
        _WORK | {"post_gate_review", "completed_project_request"}
    ),
    "control_read": frozenset(_WORK | {"post_gate_review"}),
    "document_read_scoped": frozenset(_CHAT | _WORK | {"post_gate_review"}),
    "semantic_read": frozenset(_CHAT | _WORK | {"post_gate_review", "widget_action"}),
    "verification": frozenset(_CHAT | _WORK | {"post_gate_review"}),
    "scenario_preview": frozenset(_CHAT | {"explicit_owner_request"}),
    "text_to_sql": frozenset({"user_chat_data_turn"}),  # ADR-14: nothing else, ever
    "output_proposal": frozenset(
        _CHAT | _WORK | {"post_gate_review", "widget_action", "data_steward_task"}
    ),
}

#: legacy module-YAML tool names -> the handler that serves them (a YAML entry is a declaration, never a grant)
MANIFEST_TOOL_HANDLERS: dict[str, str] = {
    "dashboard_facts": "work.dashboard_facts",
    "documents": "work.document_passages",
    "decision_package": "work.decision_package",
    "gate_candidate": "work.gate_candidate",
    "control_results": "work.control_results",
    "review_findings": "work.review_findings",
    "fpa_facts": "dashboards.tile_rows",
    "analysis_note": "agent.output_proposal",
}

#: harness invocation origins -> Step 03 origins (a machine origin never becomes a chat data turn)
HARNESS_ORIGINS: dict[str, str] = {
    "direct_api": "background",
    "proactive": "background",
    "background": "background",
    "scheduled": "scheduled_refresh",
    "tile_analysis": "widget_action",
    "refresh": "scheduled_refresh",
    "agent_pipeline": "background",
}


def origin_of(ctx: Any) -> str:
    """The Step 03 origin of a harness :class:`ServerContext` (a chat turn is a *data* turn only if the gateway's own
    record says the person asked about the data)."""
    inv = getattr(ctx, "invocation", None)
    if inv is None:
        return "background"
    if inv.origin == "user_chat_turn":
        return "user_chat_data_turn" if inv.data_question else "user_chat_turn"
    return HARNESS_ORIGINS.get(inv.origin, "background")


@dataclass(frozen=True)
class ToolDecision:
    tool: str
    allowed: bool
    reason: str
    category: str | None = None

    def public(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "allowed": self.allowed,
            "reason": self.reason,
            "category": self.category,
        }


class ToolDenied(PermissionError):
    def __init__(self, decision: ToolDecision) -> None:
        super().__init__(decision.reason)
        self.decision = decision


@dataclass
class Scope:
    """The caller's scope, from the server: tenant, principal and the permissions they hold (never from a body)."""

    tenant_id: str
    principal: str | None = None
    permissions: frozenset[str] = field(default_factory=frozenset)
    tenant_enabled: bool = True


#: a handler that needs a permission of the person the agent works for
REQUIRES: dict[str, str] = {}


def _handler_deployed(tool: str, gateway: Any = None) -> bool:
    if tool not in DEPLOYED_HANDLERS:
        return False
    if tool in GATEWAY_CAPABILITIES and gateway is not None:
        return gateway.get(tool) is not None
    return True


def decide(
    agent_id: str,
    origin: str,
    tool: str,
    scope: Scope | None = None,
    *,
    gateway: Any = None,
) -> ToolDecision:
    """May *agent_id*, invoked from *origin*, run *tool*? declared ∩ deployed ∩ origin-permitted ∩ scope."""
    agent = agents_registry.logical_for(agent_id)
    if agent is None:
        return ToolDecision(tool, False, f"unknown agent {agent_id!r}")
    if agent.status != "active":
        return ToolDecision(
            tool, False, f"{agent.id} is {agent.status}: it is not invoked"
        )
    if origin not in agent.allowed_origins:
        return ToolDecision(tool, False, f"{agent.id} is not invoked from {origin}")
    if tool not in agent.capabilities:
        return ToolDecision(tool, False, f"{tool} is not declared by {agent.id}")
    if not _handler_deployed(tool, gateway):
        return ToolDecision(
            tool, False, f"{tool}: no deployed server handler (not configured)"
        )
    cat = DEPLOYED_HANDLERS[tool]["category"]
    if origin not in ORIGIN_MATRIX.get(cat, frozenset()):
        return ToolDecision(
            tool, False, f"{tool} ({cat}) is not permitted from {origin}", cat
        )
    if scope is not None:
        if not scope.tenant_enabled:
            return ToolDecision(
                tool, False, f"{agent.id} is switched off for the organisation", cat
            )
        need = REQUIRES.get(tool)
        if need and need not in scope.permissions:
            return ToolDecision(
                tool, False, f"{tool} needs {need}, which the person does not hold", cat
            )
    return ToolDecision(tool, True, f"{tool} allowed for {agent.id} from {origin}", cat)


def effective_tools(
    agent_id: str, origin: str, scope: Scope | None = None, *, gateway: Any = None
) -> dict[str, Any]:
    """The tool set an agent really gets from an origin, with every refusal and its reason (Admin, run manifests)."""
    agent = agents_registry.logical_for(agent_id)
    declared = list(agent.capabilities) if agent else []
    decisions = [decide(agent_id, origin, t, scope, gateway=gateway) for t in declared]
    return {
        "agent_id": agent.id if agent else agent_id,
        "origin": origin,
        "policy_version": POLICY_VERSION,
        "allowed": [d.tool for d in decisions if d.allowed],
        "denied": [d.public() for d in decisions if not d.allowed],
    }


def manifest_tools(module_agent: dict[str, Any]) -> list[dict[str, Any]]:
    """A module YAML agent's ``tools:`` mapped to handlers; an unmapped name is ``not_configured``, never a grant."""
    out = []
    for t in module_agent.get("tools") or []:
        name = t.get("name")
        h = MANIFEST_TOOL_HANDLERS.get(name)
        out.append(
            {
                "name": name,
                "declared_authority": t.get("authority"),
                "handler": h,
                "state": "mapped" if h and h in DEPLOYED_HANDLERS else "not_configured",
            }
        )
    return out


def record_denial(tenant_id: str, agent_id: str, origin: str, d: ToolDecision) -> None:
    """Append the refusal to ``agent_tool_denial`` (never raises: the refusal itself already stands)."""
    try:
        from . import revisions  # noqa: PLC0415

        revisions.ensure()
        with revisions.conn() as c:
            c.execute(
                "INSERT INTO agent_tool_denial (tenant_id, agent_id, origin, tool, reason) VALUES (%s,%s,%s,%s,%s)",
                (tenant_id, agent_id, origin, d.tool, d.reason[:300]),
            )
    except Exception:  # noqa: BLE001
        logger.warning("tool denial not recorded", exc_info=True)


def require(
    tenant_id: str,
    agent_id: str,
    origin: str,
    tool: str,
    scope: Scope | None = None,
    *,
    gateway: Any = None,
    audit: bool = True,
) -> ToolDecision:
    """:func:`decide`, raising :class:`ToolDenied` (and auditing it) when the tool may not run."""
    d = decide(agent_id, origin, tool, scope, gateway=gateway)
    if not d.allowed:
        if audit:
            record_denial(tenant_id, agent_id, origin, d)
        raise ToolDenied(d)
    return d


def gateway_invoke(
    gateway: Any,
    ctx: Any,
    agent_id: str,
    capability_id: str,
    raw_input: dict[str, Any] | None,
    *,
    idempotency_key: str | None = None,
) -> Any:
    """Invoke a Harness Gateway capability *as* a logical agent: the agent policy first (it can only narrow), then
    the gateway's own checks (identity, chat-only SQL, org switch, input, bounds). Never broadens the gateway."""
    from auto_ontology.harness.contracts import CapabilityResult, PolicyDecision, new_id  # noqa: PLC0415

    origin = origin_of(ctx)
    d = decide(
        agent_id,
        origin,
        capability_id,
        Scope(ctx.tenant_id, ctx.user_id),
        gateway=gateway,
    )
    if not d.allowed:
        record_denial(ctx.tenant_id, agent_id, origin, d)
        return CapabilityResult(
            execution_id=new_id(),
            trace_id=ctx.trace_id,
            capability_id=capability_id,
            status="denied",
            error=d.reason,
            policy=PolicyDecision(allowed=False, reason=f"agent policy: {d.reason}"),
        )
    return gateway.invoke(
        ctx, capability_id, raw_input, idempotency_key=idempotency_key
    )


# ----------------------------------------------------------------------------------------------- invocation envelope


class InvocationRefused(ValueError):
    pass


#: fields a client may send to start agent work; everything else (tenant, user, role, versions) is the server's
CLIENT_FIELDS = frozenset({"work_item_ref", "reason"})


def invocation(
    tenant_id: str,
    agent_id: str,
    origin: str,
    *,
    client: dict[str, Any] | None = None,
    work_item_ref: str | None = None,
    artifact_hash: str | None = None,
    pin: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The server-built ``AgentInvocation`` envelope (§5.2). A client may only name the work item and a reason; any
    identity, scope, role or version field it sends is refused, not silently dropped (S03-A3-08)."""
    extra = set(client or {}) - CLIENT_FIELDS
    if extra:
        raise InvocationRefused(
            f"server-owned fields may not come from the client: {sorted(extra)}"
        )
    agent = agents_registry.logical_for(agent_id)
    if agent is None:
        raise InvocationRefused(f"unknown agent {agent_id!r}")
    ref = (client or {}).get("work_item_ref") or work_item_ref
    pin = pin or {}
    return {
        "agent_id": agent.id,
        "agent_version": agent.version,
        "invocation_origin": origin,
        "tenant_id": tenant_id,
        "work_item_ref": ref,
        "artifact_hash": artifact_hash,
        "prompt_bundle_hash": pin.get("bundle_hash"),
        "prompt_revisions": pin.get("revisions") or [],
        "model_profile": agent.model_profile,
        "capability_policy_version": POLICY_VERSION,
        "idempotency_key": f"{tenant_id}/{ref}/{artifact_hash or '-'}/{agent.id}@{agent.version}",
    }
