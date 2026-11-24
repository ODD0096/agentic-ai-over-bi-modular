"""Whether a chat message may reach SQL, and the gateway record of the SQL the chat agent runs (ADR-14).

The product owner's rule: text-to-SQL only for the person's own chat prompt about the database. The chat route asks
:func:`decide` for every message before the agent runs; when the answer is no, the agent is not given SQL (the
text-to-SQL graph routes to metadata only and its SQL nodes refuse). When it is yes, a gateway chat turn is opened
for the person. With the shared state (spec 2.1) the chat worker runs every query through ``Gateway.invoke``, which
enforces and logs it; without it (store unreachable) every query the agent runs is written to the gateway's call log (``harness_rag.capability_call``,
capability ``data.sql_read``, origin ``user_chat_turn``, with the basis) — payload-free, like every ledger row.
"""

from __future__ import annotations

import dataclasses
import hashlib
import logging
import re
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

# a short message that continues the previous data answer: "and per month?", "en voor 2025?", "what about Q2",
# "why?", "et par mois ?", "ولماذا؟" (spec 1.1: English, Dutch, French and Arabic; matched on the normalised text)
_FOLLOW_UP = re.compile(
    r"^\s*(?:(?:and|en|also|ook|what about|how about|wat met|en nu|now|same|zelfde|split|break it down|per|by|only|"
    r"alleen|instead|in plaats|compare|vergelijk|sort|sorteer|top|exclude|without|zonder|for|voor|why|waarom|"
    r"et|aussi|pourquoi|compar\w*|par|seulement|sans|pour)\b|"
    r"(?:و?لماذا|وماذا عن|و?قارن|و?حسب|و?لكل|فقط|بدون|و?ايضا|و?كذلك|وكم|وفي))",
    re.I,
)
MAX_FOLLOW_UP_WORDS = 12


@dataclass(frozen=True)
class Decision:
    sql_allowed: bool
    basis: str  # none | classified | explicit | follow_up
    reason: str


def decide(
    question: str,
    *,
    prediction: bool | None = None,
    previous_used_sql: bool = False,
    vocabulary: Any = None,
) -> Decision:
    """``vocabulary``: the organisation's (``harness.vocabulary``); without one only generic words count."""
    from auto_ontology.harness import intent  # noqa: PLC0415

    if prediction is True:
        return Decision(
            True, "explicit", "the person chose the prediction mode for this question"
        )
    c = intent.classify(question, vocabulary)
    if c.data_question:
        return Decision(True, "classified", c.reason)
    words = len((question or "").split())
    if (
        previous_used_sql
        and words <= MAX_FOLLOW_UP_WORDS
        and _FOLLOW_UP.search(intent._norm(question or "").strip())  # noqa: SLF001 — the same normalisation
    ):
        return Decision(
            True, "follow_up", "a short follow-up to the previous data answer"
        )
    return Decision(False, "none", c.reason)


def previous_answer_used_sql(conversation_id: Any, user_id: str | None) -> bool:
    """Whether the person's last answered turn in this conversation ran a query (read-only, owner only)."""
    if conversation_id is None or not user_id:
        return False
    try:
        import psycopg  # noqa: PLC0415

        from auto_ontology.infra.postgres import (
            FRONTEND_SCHEMA,
            get_postgres_connection_string,
        )  # noqa: PLC0415

        with psycopg.connect(
            get_postgres_connection_string(), connect_timeout=3
        ) as conn:
            row = conn.execute(
                f"SELECT m.role, m.sql_code FROM {FRONTEND_SCHEMA}.messages m "  # noqa: S608
                f"JOIN {FRONTEND_SCHEMA}.conversations c ON c.id = m.conversation_id "
                "WHERE m.conversation_id = %s AND c.user_id = %s AND m.role = 'assistant' "
                "AND m.sql_response IS NULL ORDER BY m.created_at DESC, m.id DESC LIMIT 1",
                (str(conversation_id), user_id),
            ).fetchone()
        return bool(row and row[1])
    except Exception:  # noqa: BLE001 — unknown means no follow-up
        logger.warning("could not read the previous answer", exc_info=True)
        return False


class SqlLedger:
    """The gateway turn for one chat data question, and the call-log rows for the queries the agent runs in it."""

    def __init__(
        self,
        user_id: str | None,
        conversation_id: Any,
        question: str,
        decision: Decision,
    ) -> None:
        self.turn = None
        self.routed = False  # spec 2.1: the worker runs every query through the gateway, which logs it itself
        self.seen: set[str] = set()
        try:
            from auto_ontology.harness import flags  # noqa: PLC0415

            if not (user_id and flags.harness_enabled() and decision.sql_allowed):
                return
            from auto_ontology.harness.identity import context_for_user  # noqa: PLC0415
            from auto_ontology.harness.runtime import gateway  # noqa: PLC0415

            base = context_for_user(user_id)
            self.gw = gateway()
            self.turn = self.gw.open_turn(
                dataclasses.replace(
                    base,
                    conversation_id=str(conversation_id) if conversation_id else None,
                ),
                message=question,
                marked_as_data_question=decision.basis == "explicit",
                follow_up=decision.basis == "follow_up",
            )
            from auto_ontology.harness.runtime import shared_state  # noqa: PLC0415

            self.routed = shared_state()
        except Exception:  # noqa: BLE001 — the record must not stop the answer
            logger.warning("chat SQL ledger: no gateway turn", exc_info=True)
            self.turn = None
            self.routed = False

    def harness_turn(self) -> tuple[str, str, str | None] | None:
        """What the chat worker needs to resume this turn in the shared state, or None (no turn, or not shared)."""
        if self.turn is None or not self.routed:
            return None
        return (self.turn.user_id, self.turn.invocation.turn_id or "", self.turn.conversation_id)

    def record(self, sql: str, status: str = "completed", duration_ms: int = 0) -> None:
        """One call-log row for a query the chat agent ran (hash of the SQL only, never the text or rows)."""
        if self.turn is None or self.routed or not sql or sql in self.seen:
            return
        self.seen.add(sql)
        try:
            from auto_ontology.harness.contracts import (
                CapabilityResult,
                PolicyDecision,
                new_id,
            )  # noqa: PLC0415
            from auto_ontology.harness.rag.store import record_call  # noqa: PLC0415

            result = CapabilityResult(
                execution_id=new_id(),
                trace_id=self.turn.trace_id,
                conversation_id=self.turn.conversation_id,
                capability_id="data.sql_read",
                capability_version="chat-agent",
                status=status,  # type: ignore[arg-type]
                policy=PolicyDecision(
                    allowed=True,
                    reason="chat text-to-SQL agent in the person's own data chat turn (ADR-14)",
                    authority="read",
                ),
                duration_ms=duration_ms,
            )
            record_call(
                self.turn, result, hashlib.sha256(sql.encode()).hexdigest()[:32]
            )
        except Exception:  # noqa: BLE001
            logger.warning("chat SQL ledger: record failed", exc_info=True)

    def close(self) -> None:
        if self.turn is not None:
            try:
                self.gw.close_turn(self.turn)
            except Exception:  # noqa: BLE001
                logger.debug("chat SQL ledger: close failed", exc_info=True)
