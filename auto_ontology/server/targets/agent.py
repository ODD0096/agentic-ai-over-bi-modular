"""The Step 06 agents' governed inputs (§10; prompt E's Target Advisor). No language model produces a number here.

``draft_prompts`` creates the Step 06 prompts as immutable **draft** revisions in the existing prompt library
(``ai_governance.revisions.create_draft``): the Target Advisor's reviewed text (§10.3) as a new draft revision of the
registered agent ``ff.fpa.target_advisor`` (prompt ``budgeting_fpa/ff_target_advisor``), and the allocation and
strategy challengers, the G1 decision preparer, the G1 final reviewer and the handover assistant (§10.4–10.8) as
drafts of their own keys. Activation keeps the library's evaluation and four-eyes rules; nothing here activates a
prompt. Only an organisation administrator drafts.

The agents read and propose (``TOOLS``): typed target reads, the deterministic calculation they may request, and a
proposal. They never approve, override or publish a target, never write a figure and never run Text-to-SQL (that runs
only in a person's own chat turn, ``text_sql_policy``).
"""

from __future__ import annotations

from typing import Any

from auto_ontology.server import tenancy, text_sql_policy

from . import service

#: (draft key, shipped body key, registered agent it specialises, what)
PROMPTS = (
    (
        "budgeting_fpa/ff_target_advisor",
        "budgeting_fpa/ff_targets_advisor",
        "ff.fpa.target_advisor",
        "§10.3 Target Advisor",
    ),
    (
        "budgeting_fpa/ff_targets_allocation_challenge",
        "budgeting_fpa/ff_targets_allocation_challenge",
        "ff.fpa.scenario_challenger",
        "§10.4 Allocation Reviewer",
    ),
    (
        "budgeting_fpa/ff_targets_strategy_challenge",
        "budgeting_fpa/ff_targets_strategy_challenge",
        "ff.fpa.scenario_challenger",
        "§10.5 Strategic Challenge Analyst",
    ),
    (
        "budgeting_fpa/ff_targets_g1_decision_preparer",
        "budgeting_fpa/ff_targets_g1_decision_preparer",
        "ff.work.decision_preparer",
        "§10.6 G1 Decision Preparer",
    ),
    (
        "budgeting_fpa/ff_targets_g1_final_review",
        "budgeting_fpa/ff_targets_g1_final_review",
        "ff.work.workflow_reviewer",
        "§10.7 G1 final review",
    ),
    (
        "budgeting_fpa/ff_targets_handover",
        "budgeting_fpa/ff_targets_handover",
        "ff.fpa.financial_analyst",
        "§10.8 Target-to-Budget Handover",
    ),
)
#: the typed tools a target agent may call (read/propose only; no decision, no writer, no SQL)
TOOLS = (
    "targets.definitions",
    "targets.package",
    "targets.validation",
    "targets.decision_brief",
    "baseline.metrics",
    "fpa.scenario_preview",
    "work.get_allowed_routes",
    "agent.output_proposal",
)
FORBIDDEN = (
    "targets.approve",
    "targets.submit",
    "targets.save",
    "data.sql_read",
    "fpa.approve_budget",
)
ORIGIN = "agent_task"


def tool_policy() -> dict[str, Any]:
    return {
        "tools": list(TOOLS),
        "forbidden": list(FORBIDDEN),
        "authority": ["read", "propose"],
        "text_to_sql": text_sql_policy.allowed(ORIGIN),
        "origin": ORIGIN,
    }


def require_no_sql(origin: str = ORIGIN) -> None:
    """Called before any target agent step: a background origin is refused Text-to-SQL (TP-067)."""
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
    for key, body_key, agent_id, what in PROMPTS:
        r = revisions.create_draft(
            tenant_id,
            key,
            revisions.shipped_body(body_key),
            user_id,
            reason or f"Target Processing Step 06 {what} prompt (draft).",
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
