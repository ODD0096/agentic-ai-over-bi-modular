"""The Step 05 agents' governed inputs (§11; slice P0-E). No language model produces a number here.

``draft_prompts`` creates the six Step 05 prompts (§11.1–11.6) as immutable **draft** revisions in the existing prompt
library (``ai_governance.revisions.create_draft``); activation keeps the library's evaluation and four-eyes rules.
They are specialisations of registered agents (``ff.fpa.financial_analyst``, ``ff.fpa.diagnostics``,
``ff.work.decision_preparer``), not six new services (§11.7). Only an organisation administrator drafts.

The agents' tool policy for baseline work is typed reads only (``TOOLS``); ``data.sql_read`` is never among them:
Text-to-SQL runs only in a person's own chat turn (``text_sql_policy``), never from baseline preparation or prework.
"""

from __future__ import annotations

from typing import Any

from auto_ontology.server import tenancy, text_sql_policy

from . import service

PROMPTS = (
    (
        "budgeting_fpa/ff_baseline_prepare",
        "ff.fpa.financial_analyst",
        "§11.1 Financial Baseline Analyst",
    ),
    (
        "budgeting_fpa/ff_baseline_diagnostics",
        "ff.fpa.diagnostics",
        "§11.2 Digital Diagnostics Analyst",
    ),
    (
        "budgeting_fpa/ff_baseline_evidence_check",
        "ff.fpa.financial_analyst",
        "§11.3 Baseline Evidence Reviewer",
    ),
    (
        "budgeting_fpa/ff_baseline_work_prepare",
        "ff.work.decision_preparer",
        "§11.4 Decision Preparer",
    ),
    (
        "budgeting_fpa/ff_baseline_data_quality",
        "ff.fpa.financial_analyst",
        "§11.5 Data Quality Assistant",
    ),
    (
        "budgeting_fpa/ff_baseline_handoff",
        "ff.fpa.financial_analyst",
        "§11.6 Baseline-to-Targets Handoff",
    ),
)
#: the typed tools a baseline agent may call (read/propose only; no SQL writer, no decision)
TOOLS = (
    "baseline.readiness",
    "baseline.metrics",
    "baseline.controls",
    "baseline.diagnostics",
    "baseline.lineage",
    "work.get_allowed_routes",
    "agent.output_proposal",
)
ORIGIN = "agent_task"


def tool_policy() -> dict[str, Any]:
    return {
        "tools": list(TOOLS),
        "authority": ["read", "propose"],
        "text_to_sql": text_sql_policy.allowed(ORIGIN),
        "origin": ORIGIN,
    }


def require_no_sql(origin: str = ORIGIN) -> None:
    """Called before any baseline agent step: a background origin is refused Text-to-SQL (BL-067)."""
    text_sql_policy.require(origin)


def draft_prompts(tenant_id: str, user_id: str, reason: str) -> dict[str, Any]:
    if not tenancy.is_org_admin(user_id, tenant_id):
        raise service._err(
            403,
            "ACCESS_DENIED",
            "Only an administrator of this organisation drafts a prompt "  # noqa: SLF001
            "revision.",
        )
    from auto_ontology.server.ai_governance import revisions  # noqa: PLC0415

    out = []
    for key, agent_id, what in PROMPTS:
        r = revisions.create_draft(
            tenant_id,
            key,
            revisions.shipped_body(key),
            user_id,
            reason or f"Financial Baseline Step 05 {what} prompt (draft).",
        )
        out.append(
            {
                "revision_id": r["id"],
                "prompt_key": key,
                "agent_id": agent_id,
                "revision": r["revision"],
                "status": r["status"],
                "sha256": r["body_sha256"],
                "policy_findings": r.get("policy_findings") or [],
            }
        )
    return {
        "drafts": out,
        "tool_policy": tool_policy(),
        "note": "Drafts: evaluated, reviewed by a second person and activated in Admin → Prompts, never here.",
    }
