"""Feature flags for the harness. Both default off; read on every call so a flip needs no restart."""

from __future__ import annotations

import os


def _on(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def harness_enabled() -> bool:
    """The versioned harness API (/api/harness/v1/*) exists only when this is on."""
    return _on("FRONTIER_HARNESS_ENABLED")


def rag_enabled() -> bool:
    """Document knowledge retrieval; needs the harness flag as well."""
    return harness_enabled() and _on("FRONTIER_HARNESS_RAG_ENABLED")
