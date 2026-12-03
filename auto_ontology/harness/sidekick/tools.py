"""The Sidekick's tools: each a thin wrapper around ``Gateway.invoke`` (ADR-21 §1), so every call has the gateway's
switch, ADR-14 turn rule, budget, limits, timeout, schema allow-list and call log. A tool reports its step, keeps to
the run's step budget and answers the model in short text; it never touches data another way.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from auto_ontology.harness.contracts import ServerContext
from auto_ontology.harness.gateway import Gateway
from auto_ontology.harness.sidekick import known
from auto_ontology.harness.sidekick.steps import Steps

logger = logging.getLogger(__name__)

MAX_ROWS_TO_MODEL = 50
MAX_TEXT_TO_MODEL = 6000


class Assignment(BaseModel):
    agent: str = Field(description="the agent's id, e.g. planning_forecasting")
    why: str = Field(default="", description="why an agent and not your own tools: method (its own method, not just "
                                              "reading), parallel (independent multi-step work at the same time) or "
                                              "volume (too much data for you to work through)")
    why_detail: str = Field(default="", description="one plain sentence: what this agent adds")
    task: str = Field(description="what this agent must find out, in one short sentence a finance manager understands: "
                                  "business words, no table, column or tool names")
    subtasks: list[str] = Field(description="two to four sub-tasks, in order, each a short plain step of at most twelve "
                                            "words (\"Read group EBITDA for each month of 2026\"): no table, column or "
                                            "tool names")
    hints: str = Field(default="", description="for the agent only, never shown to the person: the tables (schema.table) "
                                               "and terms you already found, so it does not search again")
    after: str = Field(default="", description="the id of another agent in this call whose result this agent needs "
                                               "first (a what-if before its budget effect); empty: it runs at once")


@dataclass
class RunBudget:
    max_steps: int
    max_questions: int
    used_steps: int = 0
    used_questions: int = 0
    used_web: int = 0
    notes: list[str] = field(default_factory=list)

    def take_step(self) -> bool:
        if self.used_steps >= self.max_steps:
            return False
        self.used_steps += 1
        return True


def _short(value: Any) -> str:
    text = json.dumps(value, default=str, ensure_ascii=False)
    return text if len(text) <= MAX_TEXT_TO_MODEL else text[:MAX_TEXT_TO_MODEL] + " …(cut)"


class ToolKit:
    """The tools of one run, bound to the person's own chat turn."""

    def __init__(
        self,
        gw: Gateway,
        turn: ServerContext,
        steps: Steps,
        budget: RunBudget,
        settings: dict[str, Any],
        *,
        ask: Callable[[dict[str, Any]], Any] | None = None,
        run_id: str = "",
    ) -> None:
        self.gw = gw
        self.turn = turn
        self.steps = steps
        self.budget = budget
        self.settings = settings
        # how a question reaches the person: LangGraph's interrupt in the running graph; tests pass their own
        self._ask = ask
        self.run_id = run_id
        self.drafted_tasks = 0
        # the team (crew.py): how an agent's model is made; the lead's own model by default
        self.team_model: Callable[[str], Any] | None = None
        # the agents of the organisation's modules switched on, by id (team.module_members; set by the lead's run)
        self.module_members: dict[str, Any] = {}
        # every result read through the gateway in this run, the team's included (crew shares the list): the
        # evidence of the answer's figure check (figure_check.py)
        self.results: list[Any] = []
        self.stop: Any = None  # a threading.Event set when a team agent's deadline passes (crew.py)
        # who makes this kit's calls, for the run's trace (trace.py): the lead, or the team member crew.py sets;
        # trace_run is the run the calls belong to (a member has no run_id of its own, so it cannot draft)
        self.agent = "chief_of_staff"
        self.trace_run = run_id
        # the person's own words of this run (and their answers): what they named is not asked again (known.py)
        self.message = ""
        self.resuming: str | None = None  # the open question a resumed run asks again to receive its answer

    # ------------------------------------------------------------------ the gateway call every tool makes

    def call(self, capability: str, payload: dict[str, Any], *, label: str | None = None,
             shape: Callable[[dict[str, Any]], Any] | None = None) -> str:
        if self.stop is not None and self.stop.is_set():  # a team agent past its deadline reads nothing more
            return "Time is up for this agent: answer now with what you have and say what is missing."
        if not self.budget.take_step():
            return f"Step limit reached ({self.budget.max_steps}); answer with what you have and say what is missing."
        step, t0 = self.steps.start(capability, label)
        r = self.gw.invoke(self.turn, capability, payload)
        self._trace(r)
        if r.status == "completed":
            if r.output:
                self.results.append(r.output)
            out = shape(r.output or {}) if shape else r.output
            self.steps.end(step, t0, "done", _detail(capability, payload, r.output or {}))
            return _short(out)
        status = "refused" if r.status in ("denied", "not_configured") else "failed"
        why = r.error or r.policy.reason or r.status
        self.steps.end(step, t0, status, why)
        return f"{capability} {r.status}: {why}"

    def _trace(self, result: Any) -> None:
        """Link the executed call to this run and agent (Flow Explorer); a kit outside a run links nothing. The link
        is bookkeeping: when it cannot be written (no trace module in this build, the table missing) the answer goes
        on and the call is reported as not linked."""
        if not self.trace_run:
            return
        try:
            from auto_ontology.harness.sidekick import trace  # noqa: PLC0415

            trace.link(self.turn.tenant_id, self.trace_run, self.agent, result)
        except Exception:  # noqa: BLE001 — never fail a tool call over its trace link
            logger.warning("tool call not linked to run %s", self.trace_run, exc_info=True)

    # ------------------------------------------------------------------ tools

    def query_data(self, sql: str, purpose: str = "") -> str:
        """Run one read-only SELECT on the organisation's warehouse (PostgreSQL). Use the catalogued schemas and tables
        from look_up_definitions. Returns columns and at most 50 rows."""
        def shape(out: dict[str, Any]) -> dict[str, Any]:
            rows = out.get("rows") or []
            return {"columns": out.get("columns"), "rows": rows[:MAX_ROWS_TO_MODEL], "row_count": out.get("row_count"),
                    "truncated": bool(out.get("truncated")) or len(rows) > MAX_ROWS_TO_MODEL}
        refused = self._outside_data_rights(sql)
        if refused:
            return refused
        return self.call("data.sql_read", {"sql": sql, "purpose": purpose[:300]}, shape=shape)

    def _outside_data_rights(self, sql: str) -> str | None:
        """The agent's data rights (Agent Store → Edit → Rights to data, server/agent_data.py): a statement that reads
        a table outside the objects picked for this agent is refused before it reaches the warehouse."""
        objects = list(self.settings.get(f"agent.{self.agent}.data_objects") or [])
        if not objects:
            return None
        from auto_ontology.server import agent_data, tenancy  # noqa: PLC0415

        t = tenancy._load(self.turn.tenant_id)  # noqa: SLF001
        if not t or not t.catalog_database:
            return None
        outside = agent_data.outside_pick(t.catalog_database, objects, sql)
        if not outside:
            return None
        return json.dumps({"error": "outside_data_rights", "tables": outside,
                           "message": "This agent may not read " + ", ".join(outside) + ": an administrator limited "
                                      "its data rights to other objects. Answer from the data it may read, or say what "
                                      "is missing."})

    def look_up_definitions(self, query: str) -> str:
        """Find tables, columns and business terms of the organisation that match the words of the question. Each hit
        gives the tables to read it from, as "schema.table: columns" — write those names in query_data as given."""
        return self.call("ontology.search", {"query": query[:500], "k": 8})

    def search_documents(self, query: str) -> str:
        """Search the organisation's documents (policies, contracts, minutes). Returns passages with their source;
        quote them as written. Never take a figure from a document: figures come from the data."""
        return self.call("knowledge.search", {"query": query[:500], "k": 5, "include_ontology": False})

    def open_passage(self, chunk_id: str) -> str:
        """Open one passage found by search_documents, re-checked for access, by its chunk_id."""
        return self.call("knowledge.fetch_evidence", {"chunk_id": chunk_id})

    def read_metrics(self, query: str = "") -> str:
        """The organisation's registered metric definitions (name, unit, owner, version) matching the words; compute a
        registered metric the way its definition says."""
        return self.call("metric.read", {"query": query[:200]})

    def read_variance(self, period: str | None = None, entity: str | None = None, region: str | None = None) -> str:
        """The FP&A cockpit's variances, exactly as the Performance & Variance dashboard shows them: group EBITDA against
        budget, each entity against budget, prior year and forecast (a missing comparison says so, never 0), the
        Upstream bridge with its checks, and the plan version behind each comparison. Take every variance from here;
        period mom (the last closed month) or ytd; entity and region as the dashboard's filters."""
        args = {k: v for k, v in (("period", period), ("entity", entity), ("region", region)) if v}
        return self.call("variance.read", args)

    def read_forecast(self, spec_id: int | None = None) -> str:
        """The organisation's approved (official) forecasts, or one prediction's card by spec_id: next month with its
        80% band, as-of date, model version and approver."""
        return self.call("forecast.read", {} if spec_id is None else {"spec_id": spec_id})

    def read_brain(self, kind: str = "released_outlook", business_object_id: str | None = None,
                   period: str | None = None, entity: str | None = None, metric: str | None = None) -> str:
        """Certified Company Brain facts — look here first for approved figures: kind "variance_case" (accepted
        variances), "approved_forecast" (approved model forecasts by month) or "released_outlook" (the CFO-released
        Latest Estimate: P&L, balance sheet and cash flow by entity and month); or one fact by business_object_id.
        Filter by period (YYYY-MM), entity ("group" or an entity id) and metric (e.g. "revenue"). Quote a figure with
        its [brain:<id>]; never present STALE or PROJECTION_PENDING as current."""
        args: dict[str, Any] = {"kind": kind}
        for k, v in (("business_object_id", business_object_id), ("period", period), ("entity", entity),
                     ("metric", metric)):
            if v:
                args[k] = v
        return self.call("brain.read", args)

    def read_plan(self, part: str = "kpis", entity: str | None = None) -> str:
        """The financial plan (three statements) the dashboards show, for the person's FP&A scope: part "resolve"
        (which version and why), "kpis", "statements" or "checks"; entity limits it to one legal entity (needed when
        the person's scope is not group-wide). Says the result's status (VERIFIED, INCOMPLETE, FAILED_CONTROL): never
        present a failed or incomplete result as verified. Read only: a plan is saved or released by people in Work."""
        args: dict[str, Any] = {"part": part}
        if entity:
            args["entity"] = entity
        return self.call("fpa.plan.read", args)

    def what_if(self, drivers: dict[str, float] | None = None) -> str:
        """A what-if on the organisation's driver model: give driver values by their label (e.g. {"Brent": 70});
        without drivers it returns the baseline with every driver and its history range. Nothing is saved. The
        drivers are the person's input: say so in the answer."""
        label = "Computed a scenario: " + ", ".join(f"{k} {v:g}" for k, v in (drivers or {}).items()) if drivers else None
        return self.call("scenario.preview", {"drivers": drivers or {}}, label=label)

    def recall_memories(self) -> str:
        """The person's and the organisation's active memories (preferences, conventions). Use them; never as a
        source of figures."""
        return self.call("memory.read", {})

    def search_web(self, query: str) -> str:
        """Search the web for market context (prices, rates, peers, news). Results are external: give their sources
        and never use them as a figure about the organisation itself."""
        if self.budget.used_web >= int(self.settings.get("web.max_searches", 3)):
            return "No more web searches allowed in this run (Admin → Agents → Web)."
        self.budget.used_web += 1
        return self.call("web.search", {"query": query[:300]}, label=f"Searched the web: {query[:60]}")

    # ------------------------------------------------------------------ the team

    def call_agents(self, assignments: list[Assignment]) -> str:
        """Only when an agent adds what your own tools cannot (a reason: method, parallel or volume), call your team ONCE: at most as many agents as your
        organisation allows at once (two unless Admin says otherwise) — pick the ones that matter most — each
        with a task and two to four sub-tasks in plain business words (the person reads them), and the tables you
        already found in hints. They work in parallel and return their findings; you then compile the
        answer. Agents: data_config (tables, definitions, baselines), planning_forecasting (approved forecasts,
        recalculation), scenario_planning (what-if on the driver model), variance_commentary (variances and their
        explanation), budget_control (budgets, commitments, capex), management_reporting (management summary, market
        context); and the agents of the organisation's modules your instructions list, by their id."""
        from auto_ontology.harness.sidekick import crew  # noqa: PLC0415

        if self.team_model is None:
            return "The team is not available here: answer yourself."
        rows = [a.model_dump() if hasattr(a, "model_dump") else dict(a) for a in assignments]
        emit = self.steps._emit or (lambda e: None)  # noqa: SLF001 — the run's own stream
        step, t0 = self.steps.start("call_agents", f"Called {len(rows)} agents")
        out = crew.run(self, rows, self.team_model, emit)
        self.steps.end(step, t0, "done", ", ".join(r.get("agent", "") for r in rows))
        return out

    # ------------------------------------------------------------------ drafts the person keeps or discards

    def _propose(self, kind: str, payload: dict[str, Any]) -> str:
        if self._ask is None or not self.run_id:
            return "Drafts are not available here."
        if not self.budget.take_step():
            return f"Step limit reached ({self.budget.max_steps})."
        step, t0 = self.steps.start(f"propose.{kind}")
        key = f"{self.run_id}:{kind}:{json.dumps(payload, sort_keys=True, default=str)}"[:500]
        r = self.gw.invoke(self.turn, "sidekick.propose", {"run": self.run_id, "kind": kind, "payload": payload},
                           idempotency_key=key)
        self._trace(r)
        if r.status != "completed":
            why = r.error or r.policy.reason or r.status
            self.steps.end(step, t0, "refused" if r.status == "denied" else "failed", why)
            return f"The draft was not made: {why}"
        out = r.output or {}
        step.label = out.get("summary") or step.label
        step.status = "waiting"
        decision = self._ask({"kind": "approval", "proposal_id": out.get("proposal_id"), "proposal_kind": kind,
                              "summary": out.get("summary")})
        decision = decision if isinstance(decision, dict) else {"status": str(decision)}
        kept = decision.get("status") == "kept"
        self.steps.end(step, t0, "done" if kept else "refused", "kept" if kept else "discarded by you")
        if kept:
            return f"The person kept it. Result: {_short(decision.get('result'))}"
        return "The person discarded the draft. Do not make it again unless they ask."

    def draft_task(self, title: str, description: str = "", owner: str = "", due: str = "") -> str:
        """Propose a task (title, what to do, owner user id or empty for the person, due date YYYY-MM-DD). The person
        sees a card and keeps or discards it; nothing is created before they keep it."""
        if self.drafted_tasks >= int(self.settings.get("tasks.max_per_run", 5)):
            return "No more draft tasks in this run (Admin → Work)."
        self.drafted_tasks += 1
        return self._propose("task", {"title": title, "description": description, "owner": owner, "due": due})

    def draft_dashboard(self, description: str, period: str = "") -> str:
        """Propose a new dashboard from a description of what it should show (and a period). The person keeps or
        discards it; it is then built from existing tiles and checked AI tiles."""
        return self._propose("dashboard", {"description": description, "period": period})

    def remember(self, text: str) -> str:
        """Propose a short memory for the person (a preference or convention they stated). They confirm it."""
        return self._propose("memory", {"text": text})

    def draft_document(self, format: str) -> str:  # noqa: A002 — the word the person uses
        """Propose a document of this conversation: docx, pdf, xlsx or pptx. The person keeps it to download it."""
        return self._propose("document", {"format": format})

    def ask_user(self, question: str, choices: list[str] | None = None, multiple: bool = False) -> str:
        """Ask the person ONE short question, only when what decides the answer (entity, period, version, scenario,
        owner, format) is neither named nor found in the data. Shape it to the question (H4): give choices when the
        answer is one of a few known options (two up to the organisation's maximum), set multiple=True when several
        may apply (which entities, which lines), and give no choices when only the person can say it (a target, a
        name, a reason). The person may always type their own answer. Do not ask what the data or documents answer."""
        if not self.settings.get("interview.enabled", True) or self._ask is None:
            return "Asking is switched off: state the assumption you make and go on."
        most = int(self.settings.get("interview.choices", 4))
        clean = list(dict.fromkeys(c.strip()[:80] for c in (choices or []) if c and c.strip()))
        if len(clean) == 1:
            return "One choice is no question: give two or more choices, or none for a typed answer."
        if len(clean) > most:
            # the organisation's maximum number of answers (Admin → Agents → Interview)
            return f"Ask again with at most {most} choices, or none for a typed answer."
        # H4 FF-H4-03: what the person already named is not asked again (in code, not only in the instructions)
        resumed = self.resuming is not None and question[:300] == self.resuming
        self.resuming = None  # only the first call after a resume is the question being answered
        why = None if resumed or not self.message else known.needless(question, self.message,
                                                                       getattr(self.turn, "tenant_id", ""))
        if why:
            said = ", ".join(f"the {k} ({v})" for k, v in why["known"].items())
            step, t0 = self.steps.start("ask_user", question[:120])
            self.steps.end(step, t0, "refused", f"not asked: the person already named {said}")
            if not why["left"]:
                return f"Do not ask: the person already named {said}. Go on with that."
            return (f"Do not ask about what the person already named ({said}). Ask only about the "
                    f"{' and the '.join(why['left'])}, or go on.")
        if self.budget.used_questions >= int(self.settings.get("interview.max_questions", 2)):
            return "No more questions allowed in this run: state the assumption you make and go on."
        self.budget.used_questions += 1
        step, t0 = self.steps.start("ask_user", question[:120])
        step.status = "waiting"
        answer_type = "text" if not clean else "multi" if multiple else "choice"
        payload = {"kind": "question", "question_id": f"q_{uuid.uuid4().hex[:16]}", "question": question[:300],
                   "choices": clean, "answer_type": answer_type}
        answer = self._ask(payload)
        self.steps.end(step, t0, "done", f"answer: {str(answer)[:200]}")
        return f"The person answered: {answer}"

    def tools(self) -> list[StructuredTool]:
        on = [self.call_agents] if self.team_model is not None else []
        on += [self.query_data, self.look_up_definitions, self.read_metrics, self.read_variance, self.read_forecast,
               self.read_plan, self.read_brain, self.what_if,
              self.search_documents, self.open_passage]
        if self.settings.get("memory.use", True):
            on.append(self.recall_memories)
        if self.settings.get("web.enabled", True):
            on.append(self.search_web)
        if self.settings.get("tasks.enabled", True):
            on.append(self.draft_task)
        if self.settings.get("dashboards.enabled", True):
            on.append(self.draft_dashboard)
        if self.settings.get("memory.use", True) and self.settings.get("memory.learn", "suggest") != "off":
            on.append(self.remember)
        if self.settings.get("docs_out.enabled", True):
            on.append(self.draft_document)
        if self.settings.get("interview.enabled", True):
            on.append(self.ask_user)
        # a plugin switched off for the Chief of Staff takes its tools away (Admin → Agents → Edit; runtime.py)
        from auto_ontology.harness.sidekick.runtime import LEAD_ID, tools_off  # noqa: PLC0415

        off = tools_off(LEAD_ID, self.settings)
        return [StructuredTool.from_function(f) for f in on if f.__name__ not in off]


def _detail(capability: str, payload: dict[str, Any], output: dict[str, Any]) -> str:
    """What opening the step line shows: the SQL, the number of rows, the sources — never more than that."""
    if capability == "data.sql_read":
        return f"{payload.get('sql', '')}\n→ {output.get('row_count', 0)} rows"
    if capability in ("knowledge.search", "ontology.search"):
        hits = output.get("hits") or []
        names = [h.get("title") or h.get("name") or h.get("document_id") or "" for h in hits[:5]]
        return f"{len(hits)} found: " + "; ".join(n for n in names if n)
    return ""
