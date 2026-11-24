"""LLM as a judge of a Chief of Staff answer (owner, 19 Nov 2026): how the lead used its team's answers.

When the Chief of Staff called a team, its final answer is graded by a separate agent (``answer_judge``, a different
model from the writer, like the skill evaluator) against a fixed rubric, given only what the run itself holds: the
person's question, each agent's task and answer, the lead's own steps after the team returned, and the final answer.

The judge reads and grades; it changes nothing. Its verdict is stored with the answer's Sidekick info
(``sidekick_message.info.judge``) so a reload shows it, and every judge run is recorded in the agent registry. The
figures were already checked against the data in code (``answer_check``); the judge does not recompute them, it checks
that the answer says what the team found.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

AGENT = "answer_judge"

# the rubric: (criterion, what a 5 means). Shown in the workspace as the judge's criteria.
RUBRIC: tuple[tuple[str, str], ...] = (
    ("Answers the question", "The answer addresses exactly what the person asked, first, without drifting."),
    ("Faithful to the team", "Every figure and finding in the answer appears in an agent's answer or the lead's own "
                             "steps; nothing is added that the team did not find."),
    ("Conflicts resolved", "Where agents disagree or a source is missing, the answer says so and says which it "
                           "follows and why; no contradiction is left silently."),
    ("Complete", "Each agent's material finding is used, or the answer explains why it is left out."),
    ("Clear and actionable", "Short, in the person's language and in business words a non-technical finance manager "
                             "reads without help (no table, column or tool names outside the sources), with the next "
                             "step or decision named."),
)
PASS_MIN = 3  # no criterion below this
PASS_MEAN = 3.8

_FENCE = re.compile(r"\n*```[a-z-]+\n.*?\n```\s*", re.S)


class Score(BaseModel):
    criterion: str
    score: int = Field(ge=1, le=5)
    reason: str = Field(description="One sentence: why this score, naming the part of the answer")


class Use(BaseModel):
    agent: str = Field(description="The agent's id exactly as given")
    use: Literal["used", "partly", "not_used", "contradicted"]
    how: str = Field(description="One sentence: what the Chief of Staff took from this agent's answer, changed or left out")


class Verdict(BaseModel):
    reasoning: str = Field(description="Think first: compare the final answer with each agent's answer and the rubric")
    scores: list[Score]
    agents: list[Use]
    issues: list[str] = Field(default_factory=list, description="At most three concrete problems, each one sentence")


JUDGE = """You judge how a Chief of Staff (an AI lead) compiled its team's answers into one answer for a person at
{org}. You see the person's question, each agent's task and answer, what the lead did itself after the team returned,
and the final answer. Judge only what is written. You also get the result of a check in code of the final answer's
figures against everything the run read: a figure listed as not found is either arithmetic on figures read (allowed
when the answer shows it as arithmetic) or not from the data. Do not recompute figures; check that the final answer
says what the team found and nothing the team did not find.

Score each criterion from 1 (poor) to 5 (excellent); 4 means good enough for the management team without edits.
Criteria:
{criteria}

For every agent, say how the lead used its answer: used, partly, not_used or contradicted, and how in one sentence.

Your reasons, the how of each agent and the issues are read by a finance manager who is not technical: plain business
words, the agents by their role ("the variance agent"), no table, column, SQL or tool names."""


def _clean(text: str) -> str:
    return _FENCE.sub("\n", text or "").strip()


def material(question: str, info: dict[str, Any], answer: str) -> str:
    """What the judge is given, from the stored run only."""
    team = info.get("team") or []
    steps = info.get("steps") or []
    lead = [s for s in steps if not s.get("agent")]
    after = next((i for i, s in enumerate(lead) if s.get("tool") == "call_agents"), None)
    own = lead[after + 1:] if after is not None else []
    parts = [f"PERSON'S QUESTION:\n{question.strip() or '(not stored)'}", "TEAM ANSWERS:"]
    for a in team:
        said = a.get("answer") or a.get("summary") or "(no answer)"  # the full answer when stored, else its headline
        parts.append(f"- agent id {a.get('id')} ({a.get('name')}), status {a.get('status')}\n  task: {a.get('task')}\n"
                     f"  answer: {said.strip()}")
    parts.append("WHAT THE LEAD DID ITSELF AFTER THE TEAM RETURNED:")
    parts += [f"- {s.get('label')} ({s.get('status')})" + (f": {str(s.get('detail'))[:600]}" if s.get("detail") else "")
              for s in own] or ["- nothing: it wrote the answer from the team's answers"]
    fc = info.get("figure_check")
    parts.append("FIGURE CHECK IN CODE: " + (
        f"{fc.get('figures')} figures; not found in what the run read: {', '.join(fc.get('not_found') or []) or 'none'}"
        if isinstance(fc, dict) else "not available for this answer"))
    parts.append(f"FINAL ANSWER:\n{_clean(answer)}")
    return "\n\n".join(parts)


def grade(v: Verdict, team_ids: list[str]) -> dict[str, Any]:
    """The stored verdict: scores in rubric order, one use per agent of the team, pass or review."""
    wanted = [c for c, _ in RUBRIC]
    by = {s.criterion: s for s in v.scores}
    scores = [{"criterion": c, "score": by[c].score, "reason": by[c].reason} for c in wanted if c in by]
    missing = [c for c in wanted if c not in by]
    mean = sum(s["score"] for s in scores) / len(scores) if scores else 0.0
    uses = {u.agent: u for u in v.agents}
    agents = [{"agent": i, "use": uses[i].use, "how": uses[i].how} if i in uses
              else {"agent": i, "use": "not_judged", "how": "The judge did not say how this agent's answer was used."}
              for i in team_ids]
    ok = not missing and all(s["score"] >= PASS_MIN for s in scores) and mean >= PASS_MEAN \
        and not any(a["use"] == "contradicted" for a in agents)
    return {"verdict": "pass" if ok else "review", "mean": round(mean, 2), "scores": scores, "missing": missing,
            "agents": agents, "issues": [str(i) for i in v.issues[:3]], "pass_rule":
            f"every criterion at least {PASS_MIN}, mean at least {PASS_MEAN}, no agent contradicted"}


def _stored(message_id: str, user_id: str) -> tuple[dict[str, Any], str, str] | None:
    """The answer's Sidekick info, its text and the question before it, for the caller's own message only."""
    import psycopg  # noqa: PLC0415

    from auto_ontology.infra.postgres import FRONTEND_SCHEMA, get_postgres_connection_string  # noqa: PLC0415
    from auto_ontology.server.chat.sidekick_chat import _info_store  # noqa: PLC0415

    store = _info_store()
    with store.connect() as c:
        row = c.execute(store.sql.SQL("SELECT conversation_id, info FROM {} WHERE message_id=%s AND user_id=%s")
                        .format(store.q("sidekick_message")), (message_id, user_id)).fetchone()
    if row is None:
        return None
    conversation_id, info = row[0], row[1] or {}
    with psycopg.connect(get_postgres_connection_string(), connect_timeout=3) as conn:
        msgs = conn.execute(
            f"SELECT id::text, role, content FROM {FRONTEND_SCHEMA}.messages "  # noqa: S608
            "WHERE conversation_id = %s ORDER BY created_at, id",
            (conversation_id,),
        ).fetchall()
    idx = next((i for i, m in enumerate(msgs) if m[0] == message_id), None)
    if idx is None:
        return None
    question = next((m[2] for m in reversed(msgs[:idx]) if m[1] == "user"), "")
    return info, str(msgs[idx][2] or ""), str(question or "")


def _save(message_id: str, user_id: str, verdict: dict[str, Any]) -> None:
    from auto_ontology.server.chat.sidekick_chat import _info_store  # noqa: PLC0415

    store = _info_store()
    with store.connect(autocommit=True) as c:
        c.execute(store.sql.SQL("UPDATE {} SET info = jsonb_set(info, '{{judge}}', %s::jsonb) "
                                "WHERE message_id=%s AND user_id=%s").format(store.q("sidekick_message")),
                  (json.dumps(verdict, default=str), message_id, user_id))


def judge(message_id: str, user_id: str, tenant_id: str, org: str, *, again: bool = False) -> dict[str, Any]:
    """Judge one stored Chief of Staff answer that used a team; the stored verdict unless *again*."""
    got = _stored(message_id, user_id)
    if got is None:
        raise LookupError("No such answer of yours.")
    info, answer, question = got
    team = info.get("team") or []
    if not team:
        raise ValueError("This answer did not use a team: there is nothing to judge.")
    if info.get("judge") and not again:
        return info["judge"]
    from auto_ontology.server import ai_budget  # noqa: PLC0415
    from auto_ontology.server.ecl_dashboard import insights  # noqa: PLC0415
    from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output  # noqa: PLC0415

    with ai_budget.for_tenant(tenant_id, "chat", agent=AGENT, subject=("chat_message", message_id)):
        llm = get_llm_client(model=insights.SLIDES_MODEL, max_tokens=2048)
        v = invoke_with_structured_output(llm, [
            SystemMessage(content=JUDGE.format(org=org, criteria="\n".join(f"- {c}: {t}" for c, t in RUBRIC))),
            HumanMessage(content=material(question, info, answer)
                         + f"\n\nScore these criteria exactly: {', '.join(c for c, _ in RUBRIC)}. "
                           f"Agent ids: {', '.join(str(a.get('id')) for a in team)}."),
        ], Verdict)
    if v is None:
        raise ValueError("The judge gave no usable verdict; try again.")
    out = grade(v, [str(a.get("id")) for a in team]) | {"model": "Claude Opus 5.5 (a different model from the writer)",
                                                        "rubric": [{"criterion": c, "text": t} for c, t in RUBRIC]}
    _save(message_id, user_id, out)
    return out


# ---------------------------------------------------------------------------------------------- before the answer

GATE = """Before a Chief of Staff (an AI lead) at {org} sends its answer, check two things only, from what is written:
1. Faithful to the team: every finding and figure in the draft is in an agent's answer, in what the lead read itself,
   or is arithmetic on those; nothing is added that nobody found.
2. Conflicts resolved: where agents disagree, or an agent failed or was partial, the draft says so and says what it
   follows; nothing is left contradictory or silently filled in.
You also get a check in code of the draft's figures. Answer ok when both hold. Otherwise give at most three fixes,
each one short instruction that names the sentence to change ("Remove the 1,612 USD m for June: no agent read it").
Never ask for more content: a fix removes, corrects or qualifies; it does not add sections."""


class GateVerdict(BaseModel):
    faithful: bool
    conflicts_resolved: bool
    fixes: list[str] = Field(default_factory=list, description="At most three short instructions, each naming the "
                                                                "sentence to change; empty when both checks hold")


def gate(question: str, team: list[dict[str, Any]], steps: list[dict[str, Any]], draft: str,
         figure_check: dict[str, Any] | None, tenant_id: str, org: str) -> dict[str, Any]:
    """The short judge before a team answer is sent (owner, 20 Nov 2026): faithful to the team and conflicts resolved,
    with at most three fixes. A judge that cannot answer lets the draft through, said so (it never blocks an answer)."""
    from auto_ontology.server import ai_budget  # noqa: PLC0415
    from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output  # noqa: PLC0415

    info = {"team": team, "steps": steps, "figure_check": figure_check}
    try:
        with ai_budget.for_tenant(tenant_id, "chat", agent=AGENT, subject=("chief_of_staff_draft", "")):
            v = invoke_with_structured_output(get_llm_client(max_tokens=700), [
                SystemMessage(content=GATE.format(org=org)),
                HumanMessage(content=material(question, info, draft)),
            ], GateVerdict)
    except Exception:  # noqa: BLE001 — the check must not stop the answer
        logger.warning("answer gate failed; the draft goes out unchecked by it", exc_info=True)
        v = None
    if v is None:
        return {"ok": True, "available": False, "fixes": []}
    fixes = [f.strip() for f in v.fixes if f.strip()][:3]
    ok = v.faithful and v.conflicts_resolved
    return {"ok": ok or not fixes, "available": True, "faithful": v.faithful,
            "conflicts_resolved": v.conflicts_resolved, "fixes": fixes if not ok else []}
