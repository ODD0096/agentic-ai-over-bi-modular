"""Text-to-SQL runs only for a prompt the person sends in chat about the database (ADR-14, product owner rule).

The product owner, verbatim: "onthoud wel dat de text sql een tool is dat alleen gebruikt moet worden als ik een prompt
stuur in chat over de database". "Text-to-SQL" here means a model writing a new SQL statement. That is allowed only for
the chat (``auto_ontology.server.chat``, and the harness ``sql_read`` capability inside a gateway-owned chat data turn).

Everywhere else a model may not write SQL: background agent tasks, the AI-tile box, the dashboard composer, scheduled
decks, insights and anything proactive. Those callers ask :func:`require` with their origin and are refused.

Running a statement that already exists and that a person saved (an AI tile added to a dashboard before this rule, a
pack tile) is not text-to-SQL: no model writes anything at that moment, the statement is fixed and guarded the same way
on every run. That keeps working.
"""

from __future__ import annotations

from typing import Literal

from fastapi import HTTPException

Origin = Literal[
    "user_chat_turn",  # the person's own chat message (the only allowed origin)
    "agent_task",  # an agent task running in the background worker
    "dashboard_tile",  # the AI-tile box on a custom dashboard
    "dashboard_composer",  # the dashboard composer writing its own tile questions
]

ALLOWED: frozenset[str] = frozenset({"user_chat_turn"})

REFUSAL = (
    "A new database query is only written for a question you ask in chat. "
    "Ask it in chat; this feature can still use your existing tiles and dashboards."
)


class TextSqlRefused(HTTPException):
    """A model was about to write SQL outside the person's own chat turn."""

    def __init__(self, origin: str) -> None:
        super().__init__(status_code=403, detail=REFUSAL)
        self.origin = origin


def allowed(origin: str) -> bool:
    return origin in ALLOWED


def require(origin: str) -> None:
    """Raise :class:`TextSqlRefused` unless ``origin`` is the person's own chat turn."""
    if not allowed(origin):
        raise TextSqlRefused(origin)
