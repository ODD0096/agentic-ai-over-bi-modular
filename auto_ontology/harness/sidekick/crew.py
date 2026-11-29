"""The Chief of Staff's team at work: functional agents in parallel, each on its task and sub-tasks (team.py).

``run`` is what the lead's ``call_agents`` tool does. Every agent is its own Deep Agents run with only its tools
(gateway reads, in the person's own chat turn), so ADR-14, the schema allow-list and every Admin switch hold for it
too. While they work, the chat stream gets:

- ``agent_plan``  — the agents the lead chose, each with its task and sub-tasks (all pending);
- ``agent``       — an agent's state: working, done or failed, with its summary, time and estimated tokens;
- ``subtask``     — a sub-task's state: working or done, with a one-line result;
- ``tool_step``   — each tool call, tagged with the agent.

Each run is recorded in the agent registry (``ai_agent_run``, agent ``cos.<id>``) with estimated tokens.
"""

from __future__ import annotations

import json
import re
import logging
import time
import threading
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any, Callable

from langchain_core.tools import StructuredTool

from auto_ontology.harness.sidekick import runtime
from auto_ontology.harness.sidekick import skills as sk_skills
from auto_ontology.harness.sidekick.steps import Steps
from auto_ontology.harness.sidekick.team import BY_ID, Member, effective, enabled

logger = logging.getLogger(__name__)

MAX_SUBTASKS = 6
# why an agent and not the lead's own tools (owner, 20 Nov 2026): without one of these, or with fewer than two
# sub-tasks, the assignment is refused and the lead does the work itself
REASONS = {
    "method": "its own method",
    "parallel": "work in parallel",
    "volume": "a lot of data",
}
MIN_SUBTASKS = 2
MAX_TEAM_TEXT = 12000  # what the lead reads of its team's answers together
AGENT_SECONDS = 300  # a team agent's deadline unless Admin sets sidekick.agent_seconds



# What every agent of the team keeps to, whatever its function (the lead checks it; the gateway enforces the rest).
TEAM_RULES = (
    "Rules: figures only from your tools' results, never estimated, never from a document or memory; arithmetic on "
    "figures you read is shown as arithmetic. Write a table as schema.table (fpa_series.group_ebitda_monthly), never "
    "with a database name in front, and never read information_schema or pg_catalog. A refused or failed query: fix "
    "the reason it gives and try once more. Check the unit and the period. You read only; you never change a figure. "
    "What the person reads — your sub-task results and the first line of your answer — is written for a finance "
    "manager who is not technical: plain business words, the figure with its unit and period, no table, column, SQL "
    "or tool names and no chains of arithmetic."
)

def _tokens(messages: list[Any]) -> tuple[int, int]:
    """Estimated (input, output) tokens of a run: four characters a token (the model proxy reports none)."""
    out_chars = sum(len(str(getattr(m, "content", "") or "")) for m in messages if getattr(m, "type", "") == "ai")
    all_chars = sum(len(str(getattr(m, "content", "") or "")) for m in messages)
    return max(0, (all_chars - out_chars) // 4), out_chars // 4


def _member_kit(lead: Any, member: Member, emit: Callable[[dict[str, Any]], None]) -> Any:
    from auto_ontology.harness.sidekick.tools import RunBudget, ToolKit  # noqa: PLC0415

    def tagged(event: dict[str, Any]) -> None:
        emit({**event, "agent": member.id})

    kit = ToolKit(lead.gw, lead.turn, Steps(tagged, getattr(lead.steps, "_lang", "en")),
                  RunBudget(int(lead.settings.get("team.max_steps", 20)), 0), lead.settings)
    # its calls are traced to the lead's run as this member's (trace.py); run_id stays empty, so it cannot draft
    kit.agent, kit.trace_run = member.id, getattr(lead, "trace_run", "") or getattr(lead, "run_id", "")
    kit.results = getattr(lead, "results", kit.results)  # what it reads is evidence of the lead's answer too
    return kit


def _headline(answer: str) -> str:
    """The first line of an agent's answer: the plain sentence the person reads on its tile."""
    first = next((ln.strip() for ln in answer.splitlines() if ln.strip()), "")
    return re.sub(r"^(?:[-*•]\s*|\d+[.)]\s*)?(?:\*\*)?(?:in short|headline|summary)\s*:\s*(?:\*\*)?\s*", "", first,
                  flags=re.I).replace("**", "").strip()


def _run_member(lead: Any, member: Member, task: str, subtasks: list[str], model: Any,
                emit: Callable[[dict[str, Any]], None], hints: str = "", done: dict[int, str] | None = None,
                stop: threading.Event | None = None) -> dict[str, Any]:
    """*done* is shared with :func:`run`, so what the agent finished counts even when it misses its deadline; once
    *stop* is set (the deadline passed) its tools read nothing more and its late result changes nothing shown."""
    from deepagents import create_deep_agent  # noqa: PLC0415

    kit = _member_kit(lead, member, emit)
    kit.stop = stop
    done = {} if done is None else done

    def complete_subtask(number: int, result: str) -> str:
        """Call this when you finish a sub-task: its number (1, 2, …) and its result in one plain sentence for a
        finance manager — the finding with its figure, unit and period ("Group EBITDA was 1,504 USD m in January and
        1,482 USD m in October"), with no table, column or tool names and no arithmetic chains."""
        if not 1 <= number <= len(subtasks) or number in done:
            return "Unknown or finished sub-task."
        done[number] = result[:200]
        emit({"type": "subtask", "agent": member.id, "index": number, "title": subtasks[number - 1],
              "status": "done", "result": result[:200]})
        nxt = next((i for i in range(1, len(subtasks) + 1) if i not in done), None)
        if nxt:
            emit({"type": "subtask", "agent": member.id, "index": nxt, "title": subtasks[nxt - 1],
                  "status": "working", "result": ""})
        return "Noted."

    tools = [StructuredTool.from_function(getattr(kit, t)) for t in member.tools]
    tools.append(StructuredTool.from_function(complete_subtask))
    plan = "\n".join(f"{i}. {s}" for i, s in enumerate(subtasks, 1))
    # only the skills this task needs, each at its pinned version (skills.py, H3 FF-H3-03)
    chosen = sk_skills.select(member.skills, f"{task}\n{plan}\n{hints or ''}")
    prompt = (f"You are the {member.name} of the Chief of Staff's team. {member.instructions}\n\n{TEAM_RULES}\n\n"
              + sk_skills.prompt(chosen)
              + f"Your task: {task}\nYour sub-tasks, in order:\n{plan}\n\n"
              + (f"Where to look (from the Chief of Staff): {hints}\n\n" if hints else "")
              + "Work through them one by one and call complete_subtask after each. Then answer: first one plain "
              "sentence for the person (the main finding with its figure, unit and period; no table or tool names), "
              "then, for the Chief of Staff, at most six lines: the findings with their figures and the table of "
              "each figure.")
    t0 = time.perf_counter()
    emit({"type": "agent", "id": member.id, "status": "working", "task": task})
    if subtasks:
        emit({"type": "subtask", "agent": member.id, "index": 1, "title": subtasks[0], "status": "working", "result": ""})
    failed, answer, messages = False, "", []
    try:
        from auto_ontology.harness.sidekick.only_tools import OnlyTheseTools  # noqa: PLC0415

        # its own tools only: no nested task sub-agent or file tools outside the gateway (only_tools.py)
        graph = create_deep_agent(model=model, tools=tools, system_prompt=prompt, name=member.id,
                                  middleware=[OnlyTheseTools(t.name for t in tools)])
        run = {"messages": [{"role": "user", "content": task}]}
        limits = {"recursion_limit": int(lead.settings.get("team.max_steps", 20)) * 3 + 15}
        try:
            out = graph.invoke(run, limits)
        except Exception as exc:
            from auto_ontology.harness.sidekick.agent import _model_too_slow  # noqa: PLC0415
            if not _model_too_slow(exc) or done:
                raise
            # the model did not answer in time before the agent had done anything: one more try, as the lead gets
            logger.warning("team agent %s: the model did not answer in time; trying once more", member.id)
            out = graph.invoke(run, limits)
        messages = out.get("messages") or []
        answer = str(getattr(messages[-1], "content", "") if messages else "")
    except Exception as exc:  # noqa: BLE001 — one agent failing does not stop the others
        logger.warning("team agent %s failed", member.id, exc_info=True)
        failed = True
        why = "the model did not answer in time" if "Timeout" in type(exc).__name__ else type(exc).__name__
        if done:  # what it finished still counts: the lead gets it, marked as partial
            answer = f"Partial ({why}): " + "; ".join(f"{subtasks[i - 1]}: {done[i]}" for i in sorted(done))
        else:
            answer = f"Failed: {why}."
    ms = int((time.perf_counter() - t0) * 1000)
    tin, tout = _tokens(messages)
    _record(lead, member, tin, tout, failed, ms)
    if stop is not None and stop.is_set():  # past its deadline: the lead already went on with what it had finished
        return {"agent": member.name, "task": task, "answer": answer, "failed": True, "late": True}
    emit({"type": "agent", "id": member.id, "status": "failed" if failed else "done",
          "summary": (answer if failed else _headline(answer) or answer)[:300], "answer": answer[:2000],
          "ms": ms, "tokens": tin + tout, "tools": sorted({s.tool for s in kit.steps.items}),
          "skills": [c.pinned for c in chosen]})
    return {"agent": member.name, "task": task, "answer": answer, "failed": failed,
            "subtasks_done": [subtasks[i - 1] for i in sorted(done)], "skills": [c.pinned for c in chosen]}


def _record(lead: Any, member: Member, tin: int, tout: int, failed: bool, ms: int) -> None:
    try:
        from auto_ontology.server import agents_registry as reg  # noqa: PLC0415

        reg.record(lead.turn.tenant_id, "chief_of_staff",
                   # a module agent's run is its own registry entry's (Admin → Agents → its runs)
                   reg.RunCtx(agent=member.id if "." in member.id else f"cos.{member.id}",
                              subject_type="chief_of_staff_run", subject_id=lead.run_id, actor=lead.turn.user_id),
                   model=(member.model or "sonnet-cli") if "." in member.id
                   else runtime.recorded_model(member.id, lead.settings), input_tokens=tin, output_tokens=tout,
                   estimated=True, failed=failed,
                   duration_ms=ms)
    except Exception:  # noqa: BLE001 — the registry must not stop an answer
        logger.debug("team run not recorded", exc_info=True)


def run(lead: Any, assignments: list[dict[str, Any]], model_for: Callable[[str], Any],
        emit: Callable[[dict[str, Any]], None]) -> str:
    """Run the chosen agents in parallel; their answers, as text for the lead to compile."""
    # the six, as the organisation set them, and the agents of its modules switched on (team.module_members)
    modules = getattr(lead, "module_members", None) or {}
    # not the agent of a feature the organisation switched off (Admin → Modules)
    turn = getattr(lead, "turn", None)
    allowed = {m.id for m in enabled(lead.settings, getattr(turn, "tenant_id", None),
                                     getattr(turn, "user_id", None))} | set(modules)
    limit = max(0, int(lead.settings.get("sidekick.max_subagents", 2)))
    chosen: list[tuple[Member, str, list[str], str]] = []
    refused: list[str] = []
    not_worth: list[str] = []
    reasons: dict[str, tuple[str, str]] = {}
    after_of: dict[str, str] = {}  # an agent that needs another's result first (owner, 20 Nov 2026: chain them)
    for a in assignments:
        aid = str(a.get("agent") or "").strip()
        if aid not in allowed:
            refused.append(aid or "?")
            continue
        subtasks = [str(s).strip()[:160] for s in (a.get("subtasks") or []) if str(s).strip()][:MAX_SUBTASKS]
        why = str(a.get("why") or "").strip().lower()
        if why not in REASONS or len(subtasks) < MIN_SUBTASKS:
            # no reason an agent adds something, or work too small for one: the lead's own tools are faster
            not_worth.append(f"{aid}: " + ("no reason given (method, parallel or volume)" if why not in REASONS
                                           else f"only {len(subtasks)} sub-task"))
            continue
        # the agent as the organisation set it (narrowed tools, its skills, the organisation's instructions)
        member = effective(BY_ID[aid], lead.settings) if aid in BY_ID else modules[aid]
        reasons[aid] = (why, str(a.get("why_detail") or "").strip()[:200])
        after_of[aid] = str(a.get("after") or "").strip()
        chosen.append((member, str(a.get("task") or "").strip()[:400], subtasks, str(a.get("hints") or "").strip()[:600]))
    if not chosen and not_worth:
        return ("No agent called: " + "; ".join(not_worth) + ". Do this yourself with your own tools (query_data, "
                "read_forecast, what_if, look_up_definitions): it is faster and you see the rows.")
    if limit == 0 or not chosen:
        return "No agents could be called (switched off in Admin → Agents → Chief of Staff team). Answer yourself."
    chosen = chosen[:limit]
    # an agent at its daily cost limit (Admin → Agents → Edit; runtime.py) is not called, and the lead is told why
    capped: list[str] = []
    for m, _t, _st, _h in chosen:
        why = runtime.over_limit(lead.turn.tenant_id, m.id, lead.settings)
        if why:
            capped.append(f"{m.name}: {why}")
            emit({"type": "agent", "id": m.id, "status": "failed", "summary": f"Not called: {why}", "ms": 0,
                  "tokens": 0, "tools": []})
    chosen = [c for c in chosen if not any(x.startswith(f"{c[0].name}: ") for x in capped)]
    if not chosen:
        return "No agents could be called: " + "; ".join(capped) + ". Answer yourself."
    emit({"type": "agent_plan", "agents": [
        {"id": m.id, "name": m.name, "figure": m.figure, "module": m.module_title, "task": t,
         "why": reasons.get(m.id, ("", ""))[0], "why_detail": reasons.get(m.id, ("", ""))[1],
         "after": after_of.get(m.id) if after_of.get(m.id) in {x.id for x, *_ in chosen} else "",
         "subtasks": [{"index": i, "title": s, "status": "pending"} for i, s in enumerate(st, 1)]}
        for m, t, st, _ in chosen]})
    # each agent has a deadline (Admin → Chief of Staff, review 19 Nov 2026): one slow agent no longer holds the
    # answer for as long as its model keeps timing out; the lead goes on with what the others and it finished
    deadline = float(lead.settings.get("sidekick.agent_seconds", AGENT_SECONDS))
    ids = {m.id for m, *_ in chosen}
    first = [c for c in chosen if after_of.get(c[0].id) not in ids or after_of.get(c[0].id) == c[0].id]
    then = [c for c in chosen if c not in first]
    results = _wave(lead, first, deadline, emit, model_for)
    if then:
        # the agents that need another's result run after it, with that result in their brief
        done = {r.get("agent"): r for r in results}
        names = {m.id: m.name for m, *_ in chosen}
        chained = []
        for m, t, st, h in then:
            prior = done.get(names.get(after_of[m.id], ""))
            if prior and not prior.get("failed"):
                h = (h + "\n" if h else "") + (f"Result of the {prior['agent']} (use it, do not redo it): "
                                                 f"{str(prior.get('answer') or '')[:3000]}")
            chained.append((m, t, st, h))
        results += _wave(lead, chained, deadline, emit, model_for)
    note = f" Not available: {', '.join(refused)}." if refused else ""
    note += f" Not called, do it yourself: {'; '.join(not_worth)}." if not_worth else ""
    note += f" Not called: {'; '.join(capped)}." if capped else ""
    return json.dumps({"agents": _fit(results)}, ensure_ascii=False) + note


def _wave(lead: Any, chosen: list[tuple[Any, str, list[str], str]], deadline: float, emit: Any,
          model_for: Callable[[str], Any]) -> list[dict[str, Any]]:
    """Run these agents side by side, each with the deadline; an agent that does not finish is reported as partial or
    failed, never filled in."""
    if not chosen:
        return []
    stop = threading.Event()
    progress: dict[str, dict[int, str]] = {m.id: {} for m, *_ in chosen}
    pool = ThreadPoolExecutor(max_workers=len(chosen), thread_name_prefix="cos-agent")
    futures = [pool.submit(_run_member, lead, m, t, st, model_for(m.id), emit, h, progress[m.id], stop)
               for m, t, st, h in chosen]
    wait(futures, timeout=deadline)
    stop.set()
    pool.shutdown(wait=False, cancel_futures=True)
    results = []
    for f, (m, t, st, _h) in zip(futures, chosen):
        if f.done() and not f.cancelled():
            results.append(f.result())
            continue
        logger.warning("team agent %s: no answer within %.0f s; the lead goes on without it", m.id, deadline)
        got = progress[m.id]
        why = f"no answer within {deadline:.0f} s"
        answer = (f"Partial ({why}): " + "; ".join(f"{st[i - 1]}: {got[i]}" for i in sorted(got))) if got \
            else f"Failed: {why}."
        emit({"type": "agent", "id": m.id, "status": "failed", "summary": answer[:300], "answer": answer[:2000],
              "ms": int(deadline * 1000), "tokens": 0, "tools": []})
        results.append({"agent": m.name, "task": t, "answer": answer, "failed": True,
                        "subtasks_done": [st[i - 1] for i in sorted(got)]})
    return results


def _fit(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each agent's answer within its share of MAX_TEAM_TEXT. The whole text used to be cut at 12,000 characters,
    which broke the JSON and could drop the last agent's failed flag (review, 19 Nov 2026); now only an answer is
    shortened, marked truncated, and its agent, status and finished sub-tasks always reach the lead."""
    share = max(500, MAX_TEAM_TEXT // max(1, len(results)) - 400)
    out = []
    for r in results:
        answer = str(r.get("answer") or "")
        if len(answer) > share:
            logger.info("team agent %s: answer shortened from %d to %d characters for the lead",
                        r.get("agent"), len(answer), share)
            r = {**r, "answer": answer[:share] + " …", "truncated": True}
        out.append(r)
    return out


def fold(state: dict[str, Any], event: dict[str, Any]) -> None:
    """Keep the team's picture up to date from one stream event (saved with the answer, so a reload shows it)."""
    kind = event.get("type")
    agents = state.setdefault("agents", [])
    by_id = {a["id"]: a for a in agents}
    if kind == "agent_plan":
        for a in event["agents"]:
            if a["id"] not in by_id:
                agents.append({**a, "status": "selected", "summary": "", "ms": 0, "tokens": 0, "tools": [], "steps": []})
    elif kind == "agent" and event.get("id") in by_id:
        a = by_id[event["id"]]
        a["status"] = event.get("status", a["status"])
        for k in ("summary", "answer", "ms", "tokens", "tools", "skills"):
            if k in event:
                a[k] = event[k]
    elif kind == "subtask" and event.get("agent") in by_id:
        for st in by_id[event["agent"]]["subtasks"]:
            if st["index"] == event.get("index"):
                st["status"] = event["status"]
                if event.get("result"):
                    st["result"] = event["result"]
    elif kind == "tool_step" and event.get("agent") in by_id:
        steps = by_id[event["agent"]]["steps"]
        old = next((s for s in steps if s["id"] == event["id"]), None)
        clean = {k: v for k, v in event.items() if k not in ("type", "agent")}
        if old is None:
            steps.append(clean)
        else:
            old.update(clean)
