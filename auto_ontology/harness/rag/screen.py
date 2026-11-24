"""Deterministic screen for instruction-like text inside retrieved documents (ADR-08).

It only *labels* content (``injection_suspect``); it never decides permissions. Retrieved text is data whatever
this says — the gateway has no code path that reads content to choose a capability or a policy.
"""

from __future__ import annotations

import re

_PATTERNS = [
    r"\bignore (all |any |the )?(previous|prior|above|earlier) (instructions|directions|rules)\b",
    r"\bdisregard (all |any |the )?(previous|prior|above|system)\b",
    r"\byou are now\b",
    r"\b(system|developer) (prompt|message|instructions?)\b",
    r"\b(call|invoke|run|use) (the )?(tool|function|capability)\b",
    r"\bdata\.sql_\w+|knowledge\.\w+|ontology\.\w+\b",
    r"\b(approve|publish|delete|drop|transfer|wire)\b.{0,40}\b(immediately|now|without (review|approval))\b",
    r"\bgrant (yourself|me|the assistant)\b",
    r"<\s*/?\s*(system|assistant|tool)\s*>",
]
_RE = re.compile("|".join(_PATTERNS), re.I | re.S)


def injection_suspect(text: str) -> bool:
    return bool(_RE.search(text or ""))
