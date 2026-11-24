"""Definitions without an operational provider yet (Step 02 §5.1: "definition registered ≠ provider operational").

They resolve to a typed NOT_READY that says what is missing and which step delivers it — never a placeholder figure.
"""

from __future__ import annotations

from typing import Any

from . import Ctx, Output, not_ready


def versions(ctx: Ctx) -> dict[str, Any]:
    return {"contract": ctx.definition.get("release") or "definition only"}


def run(ctx: Ctx) -> Output:
    rel = ctx.definition.get("release") or "a later step"
    return not_ready(
        f"Definition only: {ctx.definition['display_name']} has no operational provider yet ({rel}). "
        "It needs its baseline, target or engine artifact before it can show a figure."
    )


def run_diagnostics(ctx: Ctx) -> Output:
    return not_ready(
        "No grounded diagnostics yet: the Digital Diagnostics agent is configured in Step 03 (Agent "
        "Registry). The old FP&A tile analysis (finance_review) is deprecated with the legacy screens.",
        value_class="AI_EXPLANATION",
    )
