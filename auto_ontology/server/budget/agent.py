"""The Step 07 agents' governed inputs (§9). No language model produces a number here.

``draft_prompts`` creates the six reviewed Step 07 prompts (§9.3–9.8) as immutable **draft** revisions in the existing
prompt library (``ai_governance.revisions.create_draft``), each a specialisation of a registered agent: the BU Budget
Guide and the Submission Challenger (financial analyst / scenario challenger), the G2 and G3 decision preparers
(``ff.work.decision_preparer``), the G3 finance narrator (financial analyst) and the G3 final reviewer
(``ff.work.workflow_reviewer``). Activation keeps the library's evaluation and four-eyes rules; nothing here activates a
prompt. Only an organisation administrator drafts.

The agents read and propose (``TOOLS``): typed budget reads, the deterministic spread preview, Work's allowed routes and
a proposal. They never create, edit, submit, accept or approve a budget line or a gate (BD-090), and never run
Text-to-SQL (that runs only in a person's own chat turn, ``text_sql_policy``; BD-088).
"""

from __future__ import annotations

from typing import Any

from auto_ontology.server import tenancy, text_sql_policy

from . import service

#: (draft key, shipped body key, registered agent it specialises, what)
PROMPTS = (
    (
        "budgeting_fpa/ff_budget_owner_guide",
        "budgeting_fpa/ff_budget_owner_guide",
        "ff.fpa.financial_analyst",
        "§9.3 BU Budget Guide",
    ),
    (
        "budgeting_fpa/ff_budget_submission_challenger",
        "budgeting_fpa/ff_budget_submission_challenger",
        "ff.fpa.scenario_challenger",
        "§9.4 Submission Challenger",
    ),
    (
        "budgeting_fpa/ff_budget_g2_preparer",
        "budgeting_fpa/ff_budget_g2_preparer",
        "ff.work.decision_preparer",
        "§9.5 G2 Decision Preparer",
    ),
    (
        "budgeting_fpa/ff_budget_g3_finance_narrator",
        "budgeting_fpa/ff_budget_g3_finance_narrator",
        "ff.fpa.financial_analyst",
        "§9.6 G3 Control Narrator",
    ),
    (
        "budgeting_fpa/ff_budget_g3_work_preparer",
        "budgeting_fpa/ff_budget_g3_work_preparer",
        "ff.work.decision_preparer",
        "§9.7 G3 Work Preparer",
    ),
    (
        "budgeting_fpa/ff_budget_g3_final_review",
        "budgeting_fpa/ff_budget_g3_final_review",
        "ff.work.workflow_reviewer",
        "§9.8 G3 final review",
    ),
)
#: the typed tools a budget agent may call (read/propose only; no decision, no writer, no SQL)
TOOLS = (
    "budget.cycle",
    "budget.submission",
    "budget.reconciliation",
    "budget.spread_preview",
    "budget.approval_view",
    "targets.package",
    "work.get_allowed_routes",
    "agent.output_proposal",
)
FORBIDDEN = (
    "budget.lines_batch",
    "budget.spread_apply",
    "budget.submit",
    "budget.review",
    "budget.exception_decide",
    "budget.calculate",
    "work.decide",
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
        "scope": "the caller's own scope: a business unit owner's context never carries group or other units' figures",
    }


def require_no_sql(origin: str = ORIGIN) -> None:
    """Called before any budget agent step: a background origin is refused Text-to-SQL (BD-088)."""
    text_sql_policy.require(origin)


def draft_prompts(tenant_id: str, user_id: str, reason: str) -> dict[str, Any]:
    if not tenancy.is_org_admin(user_id, tenant_id):
        raise service._err(
            403,
            "ACCESS_DENIED",
            "Only an administrator of this organisation drafts a prompt revision.",
        )  # noqa: SLF001
    from auto_ontology.server.ai_governance import revisions  # noqa: PLC0415

    out = []
    for key, body_key, agent_id, what in PROMPTS:
        r = revisions.create_draft(
            tenant_id,
            key,
            revisions.shipped_body(body_key),
            user_id,
            reason or f"Budget submissions Step 07 {what} prompt (draft).",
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
