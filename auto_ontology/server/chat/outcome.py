"""One typed outcome for the chat's document and definition tools (spec 2.1, H6).

- ``off``          — the tool did not run: not switched on on this server, no signed-in person, not its kind of question;
- ``switched_off`` — the organisation switched it off (Admin → Tools); it did not run;
- ``failed``       — it ran and broke (search down, timeout, unreadable store): the chat says it is unavailable;
- ``declined``     — it ran and found nothing that answers: only then may the chat say nothing covers the question;
- ``found``        — it ran and ``text`` is the answer.

"Tools used" lists only the tools that ran (``failed``, ``declined``, ``found``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Kind = Literal["off", "switched_off", "failed", "declined", "found"]
RAN: frozenset[str] = frozenset({"failed", "declined", "found"})


@dataclass(frozen=True)
class ToolOutcome:
    kind: Kind
    text: str | None = None
    reason: str = ""

    @property
    def ran(self) -> bool:
        return self.kind in RAN


def off(reason: str) -> ToolOutcome:
    return ToolOutcome("off", reason=reason)


def switched_off(reason: str = "switched off for the organisation (Admin → Tools)") -> ToolOutcome:
    return ToolOutcome("switched_off", reason=reason)


def failed(reason: str) -> ToolOutcome:
    return ToolOutcome("failed", reason=reason)


def declined(reason: str = "nothing found") -> ToolOutcome:
    return ToolOutcome("declined", reason=reason)


def found(text: str) -> ToolOutcome:
    return ToolOutcome("found", text=text)


UNAVAILABLE = {
    "en": "Document search is unavailable right now, so your organisation's documents could not be checked.",
    "nl": "Zoeken in documenten is nu niet beschikbaar, dus de documenten van je organisatie konden niet worden "
    "nagekeken.",
}


def of(value: "ToolOutcome | str | None") -> ToolOutcome:
    """A tool's result as an outcome; a plain text is a found answer and ``None`` a decline (older callers)."""
    if isinstance(value, ToolOutcome):
        return value
    return found(value) if value else declined()
