"""Agent tasks: work handed to the reader's agent, carried out with tools, shown in a Linear-like overview.

A task has a status (Backlog, Todo, In progress, In review, Done, Canceled), a priority, labels and an
assignee (the agent or a person). Assigned to the agent and run, it is carried out step by step:
each step the model returns a short thought and ONE action — a tool the reader allowed
(`personal.tool_permissions`) or "finish". Every step is stored as an event (tool, input such as the SQL,
output preview, duration, error) and shown live. The tools:

  sql            read-only SQL on the organisation's own warehouse (workspace.query: one SELECT/WITH, 500 rows)
  web            a web search through the proxy's "-web" model, summarised with its sources
  plugins        search the reader's connected Outlook, SharePoint or Gmail (read only; "not connected" when not)
  email          an email draft stored in the app — the agent never sends anything
  reports        the organisation's dashboard PowerPoint (packs/reports.build_deck); files of the task's own report
  canvas         the task's report written as a page in the reader's "My canvas"

When it finishes, the agent's findings become a written report (the synthesis writer of synth.py, with
the reader's report skill): every figure must appear in a tool result (up to three attempts). The task then
waits In review: the person approves it (Done) or requests changes (the agent runs again with them).
Failures go back to Todo with the error. One worker runs tasks one at a time (Postgres advisory lock); it is started
by the app's lifespan (start() / stop()), never at import. Only the lock holder runs tasks, so a task it finds running
was cut off by a stopped process and goes back to Todo at once (not after half an hour).
Set ECL_AGENT_TASKS_WORKER=0 to keep it from starting.

Every organisation uses the same tool (8 Nov 2026): a task carries the tenant_id of the person who made it; the
agent reads that organisation's warehouse, schema and dashboard figures (workspace.py) and its prompts use the
organisation's own name and brief. Every read and write is scoped by tenant: another organisation's task is a 404.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import threading
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Literal

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, Field, create_model

from auto_ontology.server import advisory_locks, tenancy, text_sql_policy, workspace
from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output

from . import insights, personal, store

router = APIRouter()
logger = logging.getLogger(__name__)
USER_HEADER = "x-auto-ontology-user-id"
ADMIN_HEADER = "x-ecl-admin"
LOCK_KEY = advisory_locks.AGENT_TASKS  # pg_advisory_lock key for the task worker
MAX_STEPS = 12
STATUSES = ("backlog", "todo", "in_progress", "in_review", "done", "canceled")
PRIORITIES = {0: "No priority", 1: "Urgent", 2: "High", 3: "Medium", 4: "Low"}
TOOL_ACTIONS = {"sql": "sql", "web": "web_search", "plugins": "search_plugin", "email": "draft_email",
                "reports": "dashboard_report", "canvas": "write_page"}

_lock = threading.Lock()
_ready = False
_wake = threading.Event()
_stop = threading.Event()
_thread: threading.Thread | None = None
_started = False


# ---------------------------------------------------------------- storage


def _ensure() -> None:
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        store._ensure()
        store._q("""
            CREATE TABLE IF NOT EXISTS agent_task (
                id bigserial PRIMARY KEY,
                title text NOT NULL,
                description text NOT NULL DEFAULT '',
                status text NOT NULL DEFAULT 'todo',
                priority int NOT NULL DEFAULT 0,
                labels text[] NOT NULL DEFAULT '{}',
                assignee text NOT NULL DEFAULT 'agent',
                created_by text NOT NULL,
                run_state text NOT NULL DEFAULT 'idle',
                run_error text NOT NULL DEFAULT '',
                run_no int NOT NULL DEFAULT 0,
                change_request text NOT NULL DEFAULT '',
                tools jsonb,
                started_at timestamptz,
                finished_at timestamptz,
                created_at timestamptz NOT NULL DEFAULT now(),
                updated_at timestamptz NOT NULL DEFAULT now()
            );
            CREATE INDEX IF NOT EXISTS agent_task_owner ON agent_task (created_by, status);
            CREATE INDEX IF NOT EXISTS agent_task_queue ON agent_task (run_state, updated_at);
            CREATE TABLE IF NOT EXISTS agent_task_event (
                id bigserial PRIMARY KEY,
                task_id bigint NOT NULL REFERENCES agent_task(id) ON DELETE CASCADE,
                run_no int NOT NULL DEFAULT 0,
                kind text NOT NULL,
                actor text NOT NULL DEFAULT 'agent',
                tool text NOT NULL DEFAULT '',
                thought text NOT NULL DEFAULT '',
                input jsonb,
                output text NOT NULL DEFAULT '',
                ok boolean NOT NULL DEFAULT true,
                ms int NOT NULL DEFAULT 0,
                created_at timestamptz NOT NULL DEFAULT now()
            );
            CREATE INDEX IF NOT EXISTS agent_task_event_task ON agent_task_event (task_id, id);
            CREATE TABLE IF NOT EXISTS agent_task_deliverable (
                id bigserial PRIMARY KEY,
                task_id bigint NOT NULL REFERENCES agent_task(id) ON DELETE CASCADE,
                run_no int NOT NULL DEFAULT 0,
                kind text NOT NULL,
                title text NOT NULL DEFAULT '',
                payload jsonb NOT NULL DEFAULT '{}',
                created_at timestamptz NOT NULL DEFAULT now()
            );
            CREATE INDEX IF NOT EXISTS agent_task_deliverable_task ON agent_task_deliverable (task_id, id);
            CREATE TABLE IF NOT EXISTS agent_email_draft (
                id bigserial PRIMARY KEY,
                task_id bigint NOT NULL REFERENCES agent_task(id) ON DELETE CASCADE,
                run_no int NOT NULL DEFAULT 0,
                to_addrs text NOT NULL DEFAULT '',
                cc text NOT NULL DEFAULT '',
                subject text NOT NULL DEFAULT '',
                body text NOT NULL DEFAULT '',
                created_at timestamptz NOT NULL DEFAULT now()
            );
        """)
        # every row belongs to one organisation: the task to its maker's, its events, files and drafts to the task's
        with psycopg.connect(store._dsn("ecl_narrator"), autocommit=True) as conn:
            workspace.add_tenant_column(conn, "agent_task", "created_by")
            for child in ("agent_task_event", "agent_task_deliverable", "agent_email_draft"):
                conn.execute(f"ALTER TABLE {child} ADD COLUMN IF NOT EXISTS tenant_id text")
                conn.execute(f"UPDATE {child} c SET tenant_id=t.tenant_id FROM agent_task t "
                             "WHERE c.task_id=t.id AND c.tenant_id IS NULL")
                workspace.add_tenant_column(conn, child)
            conn.execute("CREATE INDEX IF NOT EXISTS agent_task_tenant ON agent_task (tenant_id, created_by, status)")
        _ready = True


def _jsonable(x: Any) -> Any:
    return json.loads(json.dumps(x, default=_plain))


def _plain(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    return str(v)


def _event(task_id: int, run_no: int, kind: str, *, actor: str = "agent", tool: str = "", thought: str = "",
           input: Any = None, output: str = "", ok: bool = True, ms: int = 0) -> None:
    store._q("INSERT INTO agent_task_event (task_id, run_no, kind, actor, tool, thought, input, output, ok, ms, tenant_id) "
             "SELECT %s,%s,%s,%s,%s,%s,%s,%s,%s,%s, tenant_id FROM agent_task WHERE id=%s",
             (task_id, run_no, kind, actor, tool, thought[:600], json.dumps(input, default=_plain) if input is not None else None,
              output[:4000], ok, ms, task_id))
    store._q("UPDATE agent_task SET updated_at=now() WHERE id=%s", (task_id,))


# ---------------------------------------------------------------- the data the SQL tool sees


MAX_ROWS = 500


def schema_text(t: tenancy.Tenant) -> str:
    """The organisation's tables and columns with their catalog descriptions."""
    return workspace.schema(t)


def run_sql(t: tenancy.Tenant, sql: str) -> tuple[list[str], list[dict[str, Any]]]:
    """One read-only SELECT/WITH on the organisation's own warehouse (workspace.query guards it), at most 500 rows."""
    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    q = tenantdb.guard(sql)
    rows = workspace.query(t, f"SELECT * FROM ({q}) AS agent_query LIMIT {MAX_ROWS}")
    cols = list(rows[0].keys()) if rows else []
    return cols, rows


def _table(cols: list[str], rows: list[dict[str, Any]], limit: int = 30) -> str:
    def cell(v: Any) -> str:
        if isinstance(v, float):
            return f"{v:.6g}" if abs(v) < 1 else f"{v:.2f}"
        return "" if v is None else str(v)

    out = [" | ".join(cols)] + [" | ".join(cell(r.get(c)) for c in cols) for r in rows[:limit]]
    if len(rows) > limit:
        out.append(f"… {len(rows) - limit} more rows")
    return "\n".join(out)


# ---------------------------------------------------------------- the other tools


class WebResult(BaseModel):
    summary: str = Field(description="At most 150 words; every figure followed by its source in brackets, e.g. (source: example.org)")
    sources: list[str] = Field(default_factory=list, description="The URLs used")


def web_search(t: tenancy.Tenant, query: str) -> str:
    base = str(getattr(get_llm_client(), "model_name", ""))
    llm = get_llm_client(model=base + "-web", max_tokens=1500)
    out = invoke_with_structured_output(llm, [
        SystemMessage(content="Search the web and answer in at most 150 words with the sources you used. The question comes "
                              f"from an analyst working for {workspace.brief(t)}. Never give figures about {t.display_name} "
                              "itself: its figures come only from its own data. Every figure from the web is followed by its "
                              "source in brackets, e.g. (source: example.org)."),
        HumanMessage(content=query[:500]),
    ], WebResult)
    if out is None:
        raise RuntimeError("The web search gave no usable answer")
    return out.summary.strip() + ("\nSources: " + ", ".join(out.sources[:6]) if out.sources else "")


def _http_json(url: str, token: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/json",
                                          **({"Content-Type": "application/json"} if body is not None else {})})
    with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310 — fixed Microsoft / Google hosts
        return json.loads(r.read())


def search_plugin(uid: str, plugin: str, query: str) -> str:
    """Read-only search in a connected plugin. Says so plainly when it is not connected."""
    from . import plugins  # noqa: PLC0415 — only when the tool is used

    plugin = (plugin or "").lower().strip()
    if plugin not in ("outlook", "sharepoint", "gmail"):
        return "Unknown plugin: use outlook, sharepoint or gmail."
    try:
        token = plugins.access_token(uid, plugin)
    except Exception as exc:  # noqa: BLE001
        return f"{plugin} could not be reached: {exc}"
    if not token:
        return f"{plugin} is not connected for this person (Plugins page). Nothing was searched."
    q = query.strip()[:200]
    if plugin == "outlook":
        url = ("https://graph.microsoft.com/v1.0/me/messages?$top=10&$select=subject,from,receivedDateTime,bodyPreview&$search="
               + urllib.parse.quote(f'"{q}"'))
        hits = _http_json(url, token).get("value", [])
        return "\n".join(f"- {m.get('receivedDateTime', '')[:10]} · {((m.get('from') or {}).get('emailAddress') or {}).get('name', '')}"
                         f" · {m.get('subject', '')}: {m.get('bodyPreview', '')[:200]}" for m in hits) or "No messages found."
    if plugin == "sharepoint":
        res = _http_json("https://graph.microsoft.com/v1.0/search/query", token,
                         {"requests": [{"entityTypes": ["driveItem"], "query": {"queryString": q}, "size": 10}]})
        hits = [h for v in res.get("value", []) for c in v.get("hitsContainers", []) for h in c.get("hits", [])]
        return "\n".join(f"- {(h.get('resource') or {}).get('name', '')} ({(h.get('resource') or {}).get('webUrl', '')}): "
                         f"{re.sub('<[^>]+>', '', h.get('summary') or '')[:200]}" for h in hits) or "No documents found."
    lst = _http_json("https://gmail.googleapis.com/gmail/v1/users/me/messages?maxResults=10&q=" + urllib.parse.quote(q), token)
    out = []
    for m in lst.get("messages", [])[:10]:
        msg = _http_json(f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{m['id']}?format=metadata"
                         "&metadataHeaders=Subject&metadataHeaders=From&metadataHeaders=Date", token)
        h = {x["name"]: x["value"] for x in (msg.get("payload") or {}).get("headers", [])}
        out.append(f"- {h.get('Date', '')} · {h.get('From', '')} · {h.get('Subject', '')}: {msg.get('snippet', '')[:200]}")
    return "\n".join(out) or "No messages found."


# ---------------------------------------------------------------- the agent


TOOL_DOCS = {
    "sql": "- sql: run ONE read-only PostgreSQL query on the organisation's data (the tables below). Fill `sql` and `purpose` "
           "(the question the result answers, in plain words — it titles the table in the report). Point-in-time balances "
           "(snapshots, stock levels) are read at one date, never summed across dates. Prefer few, focused queries that "
           "return the figures the report needs.",
    "web": "- web_search: search the web for definitions, regulation, market or industry context. Fill `query`.",
    "plugins": "- search_plugin: search the person's connected mail or documents, read only. Fill `plugin` (outlook, sharepoint or "
               "gmail) and `query`.",
    "email": "- draft_email: prepare an email draft for the person to send (you never send anything). Fill `to`, `cc` (optional), "
             "`subject` and `body`. Every figure in the body must come from your tool results or the organisation's figures "
             "above; write amounts the way a business reader reads them (304.6M, 1.14M, 9.6%), rounded from the result, never "
             "as raw numbers like 304608609.97. Never compute differences or growth rates yourself: give both values instead.",
    "reports": "- dashboard_report: prepare the dashboard PowerPoint. Fill `dashboards` (dashboard ids from the list below, "
               "comma-separated, or 'all'), `period` (one of the periods below) and optionally `filters` "
               "(filter=value pairs, comma-separated, or 'all').",
    "canvas": "- write_page: write the final report as a page in the person's \"My canvas\" when you finish. Fill `title`.",
}


def _agent(uid: str, t: tenancy.Tenant) -> dict[str, Any]:
    """The person's agent; unnamed, it carries the organisation's own assistant name."""
    a = personal.agent(uid)
    if a.get("name") == personal.DEFAULT_AGENT["name"] and t.persona_name:
        a = {**a, "name": t.persona_name}
    return a


def tenant_by_id(tenant_id: str | None) -> tenancy.Tenant:
    """The organisation a stored task belongs to."""
    for t in tenancy.all_tenants():
        if t.tenant_id == tenant_id:
            return t
    raise LookupError(f"No organisation {tenant_id!r} for this task")


def _report_scope(t: tenancy.Tenant, uid: str) -> str:
    """For the dashboard_report tool: the organisation's dashboards, periods and filters (no figures)."""
    from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415

    pack = D.pack_for(t)
    dash = "; ".join(f"{d['id']} ({d['title']})" for d in D.visible_dashboards(t, pack, uid))
    periods = ", ".join(f"{p['value']} ({p['label']})" for p in D.pack_periods(pack))
    filters = ", ".join(f"{f['id']} ({f['label']})" for f in pack.get("filters", [])) or "none"
    return (f"Dashboards: {dash or 'none'}\nPeriods: {periods} (default {D.default_period(pack)})\nFilters: {filters}")


SYSTEM = """You are {name}, the analyst agent of {app} for {org}, carrying out a task for {reader}.
Whose data this is: {brief}.
Work step by step: each step give ONE action and a short `thought` (one sentence, shown to the person in the activity log).
After each action you see its result.

TOOLS you may use for this task (no others):
{tools}
- finish: when you have what the task needs. Fill `deliver` ('report' when the task asks for a report, an analysis or anything
  written up; 'answer' for a short reply) and `summary` (one or two sentences: what you did and found).

RULES
- Data only comes from tools and from the organisation's figures below. Never invent or estimate a figure.
- Plan briefly, then act. At most {max_steps} steps in total; finish well before that.
- After `finish` with deliver 'report', the report is written from your tool results (every figure must appear in them).
- Never send anything; drafts are for the person.

THE ORGANISATION'S HEADLINE FIGURES (from its own dashboards, written exactly as they show them):
{facts}

THE ORGANISATION'S DATA (PostgreSQL, read only):
{schema}"""


def _step_model(actions: list[str]) -> type[BaseModel]:
    return create_model(
        "AgentStep",
        thought=(str, Field(description="One short sentence for the activity log: what you do now and why")),
        action=(Literal[tuple(actions)], Field(description="The tool to use, or finish")),  # type: ignore[valid-type]
        sql=(str, Field(default="", description="sql: the query")),
        purpose=(str, Field(default="", description="sql: the question this query answers")),
        query=(str, Field(default="", description="web_search / search_plugin: what to search for")),
        plugin=(str, Field(default="", description="search_plugin: outlook, sharepoint or gmail")),
        to=(str, Field(default="", description="draft_email: recipients")),
        cc=(str, Field(default="", description="draft_email: copy")),
        subject=(str, Field(default="", description="draft_email: subject")),
        body=(str, Field(default="", description="draft_email: body")),
        dashboards=(str, Field(default="all", description="dashboard_report: dashboard ids, comma-separated, or 'all'")),
        filters=(str, Field(default="all", description="dashboard_report: filter=value pairs, comma-separated, or 'all'")),
        period=(str, Field(default="", description="dashboard_report: one of the organisation's periods")),
        title=(str, Field(default="", description="write_page: the page title")),
        deliver=(str, Field(default="report", description="finish: report or answer")),
        summary=(str, Field(default="", description="finish: one or two sentences")),
    )


class Stopped(Exception):
    pass


def _check_stop(task_id: int) -> None:
    row = store._q("SELECT run_state FROM agent_task WHERE id=%s", (task_id,), one=True)
    if not row or row["run_state"] == "stopping":
        raise Stopped


def _lang_of(text: str) -> str:
    return "ar" if re.search(r"[؀-ۿ]", text or "") else "en"


def task_tools(perms: dict[str, bool]) -> list[str]:
    """The tools a task may use. A task runs in the background, not in the person's chat, so the model never writes
    SQL here (ADR-14); the dashboards' figures still reach it. A granted "sql" permission is kept but has no effect."""
    return [k for k, v in perms.items() if v and (k != "sql" or text_sql_policy.allowed("agent_task"))]


def run(task_id: int) -> None:
    """Carry out one queued task (the worker calls this)."""
    from . import synth  # noqa: PLC0415 — the synthesis writer, loaded when a task runs

    task = store._q("UPDATE agent_task SET run_state='running', status='in_progress', run_error='', run_no=run_no+1, "
                    "started_at=now(), finished_at=NULL, updated_at=now() WHERE id=%s AND run_state='queued' RETURNING *",
                    (task_id,), one=True)
    if not task:
        return
    uid, run_no = task["created_by"], task["run_no"]
    try:
        tenant = tenant_by_id(task.get("tenant_id"))
    except Exception as exc:  # noqa: BLE001 — without its organisation the task cannot read any data
        msg = f"{type(exc).__name__}: {exc}"[:1000]
        store._q("UPDATE agent_task SET status='todo', run_state='failed', run_error=%s, finished_at=now(), updated_at=now() "
                 "WHERE id=%s", (msg, task_id))
        _event(task_id, run_no, "error", thought="The run failed", output=msg, ok=False)
        return
    perms = personal.tool_permissions(uid)
    allowed_tools = task_tools(perms)
    store._q("UPDATE agent_task SET tools=%s WHERE id=%s", (json.dumps(perms), task_id))
    agent = _agent(uid, tenant)
    _event(task_id, run_no, "status", thought=f"{agent['name']} started" + (" again, with the requested changes" if task["change_request"] else ""),
           input={"tools": [_tool_labels()[k] for k in allowed_tools]})
    lang = _lang_of(task["title"] + " " + task["description"])
    money = synth._currency(uid)
    try:
        pref = personal.chart_preference(uid)
    except Exception:  # noqa: BLE001
        pref = None
    answers: list[dict[str, Any]] = []
    notes: list[str] = [f"Task: {task['title']}. {task['description']}".strip()]
    try:
        facts = workspace.facts_text(tenant, uid)
    except Exception as exc:  # noqa: BLE001 — the agent can still query the data itself
        logger.warning("No dashboard figures for task %s: %s", task_id, exc)
        facts = ""
    if facts:
        notes.append("The organisation's headline figures (its dashboards):\n" + facts)
    if task["change_request"]:
        notes.append("The reviewer asked for these changes: " + task["change_request"])
    page_title = ""
    finish: dict[str, Any] | None = None

    actions = [TOOL_ACTIONS[k] for k in allowed_tools] + ["finish"]
    Step = _step_model(actions)
    tools = "\n".join(TOOL_DOCS[k] for k in allowed_tools) or "(none — you can only finish)"
    if perms.get("reports"):
        tools += "\n\nFOR dashboard_report:\n" + _report_scope(tenant, uid)
    system = SYSTEM.format(org=tenant.display_name, app=tenant.app_name, brief=workspace.brief(tenant), name=agent["name"],
                           reader="the person who gave it", tools=tools, max_steps=MAX_STEPS,
                           facts=facts or "(not available)",
                           schema="(no SQL in tasks: a new database query is only written for a question the person asks in chat)")
    system += "\n\nHOW THE PERSON WANTS REPORTS WRITTEN:\n" + personal.skill_text(uid, "report")
    ask = f"{_key(task_id).upper()}: {task['title']}\n\n{task['description'] or ''}".strip()
    if task["change_request"]:
        ask += "\n\nCHANGES REQUESTED BY THE REVIEWER (do these):\n" + task["change_request"]
    msgs: list[Any] = [SystemMessage(content=system), HumanMessage(content=ask)]
    llm = get_llm_client(max_tokens=2500)

    def allowed_numbers() -> set[str]:
        shaped = [synth.shape(a, money, pref) for a in answers]
        return synth.evidence(shaped, "\n".join(notes), money)[1]

    try:
        for n in range(1, MAX_STEPS + 1):
            _check_stop(task_id)
            started = time.time()
            step = invoke_with_structured_output(llm, msgs, Step)
            if step is None:
                _event(task_id, run_no, "step", tool="think", thought="The model gave no usable step; trying again", ok=False)
                msgs.append(HumanMessage(content="Your last reply was not a valid step. Give one action."))
                continue
            act, ok, out, inp = step.action, True, "", None
            try:
                if act == "sql":
                    inp = {"sql": step.sql, "purpose": step.purpose}
                    text_sql_policy.require("agent_task")  # never reached: "sql" is not offered; refused if named anyway
                    cols, rows = run_sql(tenant, step.sql)
                    answers.append({"message_id": f"task-{task_id}-{run_no}-{n}", "question": step.purpose or step.thought,
                                    "text": step.thought, "rows": rows[:200], "columns": cols, "sql": step.sql,
                                    "renderer": "table", "saved_at": datetime.now(timezone.utc).isoformat(),
                                    "saved_by": agent["name"]})
                    out = f"{len(rows)} rows" + ("" if len(rows) < MAX_ROWS else f" (first {MAX_ROWS})") + "\n" + _table(cols, rows)
                elif act == "web_search":
                    inp = {"query": step.query}
                    out = web_search(tenant, step.query)
                    notes.append(f"Web search '{step.query}': {out}")
                elif act == "search_plugin":
                    inp = {"plugin": step.plugin, "query": step.query}
                    out = search_plugin(uid, step.plugin, step.query)
                    notes.append(f"{step.plugin} search '{step.query}':\n{out}")
                elif act == "draft_email":
                    inp = {"to": step.to, "cc": step.cc, "subject": step.subject}
                    misses = sorted(x for x in insights._nums(step.body + " " + step.subject) if x not in allowed_numbers())
                    if misses:
                        ok, out = False, ("Not saved: these numbers are not in your tool results: " + ", ".join(misses)
                                          + ". Write the draft again with figures from your results only, rounded the usual"
                                          " way (304.6M); do not compute differences or percentages yourself.")
                    else:
                        store._q("INSERT INTO agent_email_draft (task_id, run_no, to_addrs, cc, subject, body, tenant_id) "
                                 "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                                 (task_id, run_no, step.to[:500], step.cc[:500], step.subject[:300], step.body[:8000],
                                  tenant.tenant_id))
                        out = f"Draft saved for {step.to or 'the recipient'}: “{step.subject}”. It is not sent."
                elif act == "dashboard_report":
                    inp = {"dashboards": step.dashboards or "all", "period": step.period, "filters": step.filters or "all"}
                    out = dashboard_report(tenant, uid, task_id, run_no, task["title"], inp)
                    notes.append("The dashboard report says: " + out)
                elif act == "write_page":
                    inp = {"title": step.title}
                    page_title = (step.title or task["title"])[:200]
                    out = f"The report will be written to the page “{page_title}” in My canvas when you finish."
                elif act == "finish":
                    inp = {"deliver": step.deliver, "summary": step.summary}
                    finish = {"deliver": "answer" if step.deliver == "answer" else "report", "summary": step.summary}
                    out = step.summary
            except Exception as exc:  # noqa: BLE001 — a tool error is shown to the model and the person
                ok, out = False, f"{type(exc).__name__}: {exc}"[:1500]
            _event(task_id, run_no, "step", tool=act, thought=step.thought, input=inp, output=out, ok=ok,
                   ms=int((time.time() - started) * 1000))
            if act == "finish":
                break
            msgs.append(AIMessage(content=json.dumps(step.model_dump(exclude_defaults=True))))
            left = MAX_STEPS - n
            msgs.append(HumanMessage(content=f"RESULT ({'ok' if ok else 'error'}):\n{out[:6000]}\n\n"
                                             + (f"{left} steps left." if left > 2 else "Finish now.")))
        if finish is None:
            finish = {"deliver": "report", "summary": "The step limit was reached; the report is written from what was found."}
            _event(task_id, run_no, "system", thought="The step limit was reached", ok=False)
        _check_stop(task_id)
        _deliver(task, tenant, run_no, uid, lang, money, pref, answers, notes, finish, page_title, perms)
        store._q("UPDATE agent_task SET status='in_review', run_state='idle', change_request='', finished_at=now(), updated_at=now() "
                 "WHERE id=%s", (task_id,))
        _event(task_id, run_no, "status", thought="Ready for your review")
    except Stopped:
        store._q("UPDATE agent_task SET status='todo', run_state='idle', finished_at=now(), updated_at=now() WHERE id=%s", (task_id,))
        _event(task_id, run_no, "status", thought="Stopped")
    except Exception as exc:  # noqa: BLE001
        logger.exception("Agent task %s failed", task_id)
        msg = f"{type(exc).__name__}: {exc}"[:1000]
        store._q("UPDATE agent_task SET status='todo', run_state='failed', run_error=%s, finished_at=now(), updated_at=now() WHERE id=%s",
                 (msg, task_id))
        _event(task_id, run_no, "error", thought="The run failed", output=msg, ok=False)


def dashboard_report(t: tenancy.Tenant, uid: str, task_id: int, run_no: int, task_title: str, inp: dict[str, str]) -> str:
    """The organisation's dashboard PowerPoint (the same deck as its Reports page), stored as a deliverable. Returns
    the dashboards' headline figures for the model: every one is a dashboard row."""
    from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415
    from auto_ontology.server.packs import reports as R  # noqa: PLC0415

    pack = D.pack_for(t)
    known = {d["id"]: d for d in D.visible_dashboards(t, pack, uid)}
    asked = [x.strip() for x in (inp.get("dashboards") or "").split(",") if x.strip() and x.strip().lower() != "all"]
    ids = [x for x in asked if x in known] or list(known)
    unknown = [x for x in asked if x not in known]
    periods = {p["value"] for p in D.pack_periods(pack)}
    period = inp.get("period") if inp.get("period") in periods else D.default_period(pack)
    filter_ids = {f["id"] for f in pack.get("filters", [])}
    filters: dict[str, str] = {}
    for pair in (inp.get("filters") or "").split(","):
        k, _, v = pair.partition("=")
        if k.strip() in filter_ids and v.strip() and v.strip().lower() != "all":
            filters[k.strip()] = v.strip()
    pptx, slides = R.build_deck(t, ids, period, filters, None, uid, None)
    f = workspace.facts(t, uid, period)
    heads = [d for d in f["dashboards"] if d["id"] in ids]
    as_of = (f.get("windows") or {}).get("cur_end") or date.today().isoformat()
    titles = [known[i]["title"] for i in ids]
    headline = "; ".join((d["badges"] + d["headline"])[0] for d in heads if d["badges"] or d["headline"])[:400]
    title = f"Dashboard PowerPoint · {', '.join(titles) if len(titles) <= 3 else f'{len(titles)} dashboards'} · {f['period']}"
    store._q("INSERT INTO agent_task_deliverable (task_id, run_no, kind, title, payload, tenant_id) "
             "VALUES (%s,%s,'dashboard_report',%s,%s,%s)",
             (task_id, run_no, title[:300], json.dumps({
                 "headline": headline, "as_of": str(as_of)[:10], "dashboards": ids, "period": period, "filters": filters,
                 "slides": slides, "file_name": f"{t.display_name} dashboard report {str(as_of)[:10]}.pptx",
                 "pptx_b64": base64.b64encode(pptx).decode()}), t.tenant_id))
    lines = [f"Prepared {slides} slides for {', '.join(titles)} ({f['period']}"
             + (", " + ", ".join(f"{k} {v}" for k, v in filters.items()) if filters else "") + ")."]
    if unknown:
        lines.append("Not dashboards of this organisation (left out): " + ", ".join(unknown))
    for d in heads:
        lines.append(f"{d['title']}: " + "; ".join(d["badges"] + d["headline"]))
    return "\n".join(lines)


def _deliver(task: dict[str, Any], tenant: tenancy.Tenant, run_no: int, uid: str, lang: str, money: Any, pref: str | None,
             answers: list[dict[str, Any]], notes: list[str], finish: dict[str, Any], page_title: str,
             perms: dict[str, bool]) -> None:
    from . import synth  # noqa: PLC0415

    task_id = task["id"]
    shaped = [synth.shape(a, money, pref) for a in answers]
    note_text = "\n".join(notes)[:6000]
    ev, allowed = synth.evidence(shaped, note_text, money)
    if finish["deliver"] == "answer" or (not answers and len(notes) <= 1):
        text = finish["summary"] or "Done."
        misses = synth.ungrounded(text, allowed)
        store._q("INSERT INTO agent_task_deliverable (task_id, run_no, kind, title, payload, tenant_id) "
                 "VALUES (%s,%s,'answer','Answer',%s,%s)",
                 (task_id, run_no, json.dumps({"text": text, "grounded": not misses, "ungrounded_numbers": misses}),
                  tenant.tenant_id))
        return
    started = time.time()
    page_line = (f"{_key(task_id)}: {task['title']}. Organisation: {workspace.brief(tenant)}. "
                 "The answers below are the queries the agent ran for it.")
    out, attempts, model = synth._write(personal.skill_text(uid, "report"), lang, page_line, ev, allowed, money,
                                        tenant=tenant)
    misses = synth.ungrounded(synth._all_text(out), allowed)
    n = len(shaped)
    synthesis = {
        "title": out.title, "headline": out.headline, "bullets": out.bullets[:3],
        "sections": [{"heading": s.heading, "answers": [i for i in s.answers if 1 <= i <= n], "paragraphs": s.paragraphs[:2],
                      "takeaway": s.takeaway} for s in out.sections[:6]],
        "recommendations": [r.model_dump() for r in out.recommendations[:5]],
        "open_questions": out.open_questions[:4],
        "grounding": {"grounded": not misses, "ungrounded_numbers": misses, "attempts": attempts},
        "model": model, "seconds": round(time.time() - started, 1), "stored": False,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    payload = {"synthesis": {lang: synthesis}, "answers": _jsonable(answers), "notes": note_text, "lang": lang,
               "files": bool(perms.get("reports")), "summary": finish["summary"]}
    row = store._q("INSERT INTO agent_task_deliverable (task_id, run_no, kind, title, payload, tenant_id) "
                   "VALUES (%s,%s,'report',%s,%s,%s) RETURNING id",
                   (task_id, run_no, out.title, json.dumps(payload), tenant.tenant_id), one=True)
    _event(task_id, run_no, "step", tool="write_report", thought=f"Wrote the report “{out.title}”",
           input={"answers": n}, output=out.headline + ("" if not misses else f"\n(numbers not found in the results: {', '.join(misses)})"),
           ok=not misses, ms=int((time.time() - started) * 1000))
    if page_title and perms.get("canvas"):
        page_id = write_page(uid, page_title, synthesis, answers, tenant.tenant_id)
        store._q("INSERT INTO agent_task_deliverable (task_id, run_no, kind, title, payload, tenant_id) VALUES (%s,%s,'page',%s,%s,%s)",
                 (task_id, run_no, page_title, json.dumps({"page_id": page_id, "report_id": row["id"]}), tenant.tenant_id))
        _event(task_id, run_no, "step", tool="write_page", thought=f"Wrote the page “{page_title}” in My canvas", input={"page_id": page_id})


# ---------------------------------------------------------------- a page from the report


def _text(t: str, marks: list[str] | None = None) -> dict[str, Any]:
    node: dict[str, Any] = {"type": "text", "text": t}
    if marks:
        node["marks"] = [{"type": m} for m in marks]
    return node


def _p(t: str, marks: list[str] | None = None) -> dict[str, Any]:
    return {"type": "paragraph", "content": [_text(t, marks)]} if t else {"type": "paragraph"}


def _h(t: str, level: int = 2) -> dict[str, Any]:
    return {"type": "heading", "attrs": {"level": level}, "content": [_text(t)]}


def _ul(items: list[str]) -> dict[str, Any]:
    return {"type": "bulletList", "content": [{"type": "listItem", "content": [_p(i)]} for i in items if i]}


def page_doc(synthesis: dict[str, Any], answers: list[dict[str, Any]]) -> dict[str, Any]:
    """The report as TipTap JSON (StarterKit nodes, saved answers as eclAnswer nodes)."""
    body: list[dict[str, Any]] = [_p(synthesis["headline"], ["bold"]), _h("Executive summary"), _ul(synthesis["bullets"])]
    for s in synthesis["sections"]:
        body.append(_h(s["heading"]))
        body += [_p(x) for x in s["paragraphs"]]
        if s.get("takeaway"):
            body.append({"type": "paragraph", "content": [_text("Takeaway: ", ["bold"]), _text(s["takeaway"])]})
    if synthesis["recommendations"]:
        body += [_h("Recommendations"), _ul([f"{r['action']} — {r['owner']}: {r['why']}" for r in synthesis["recommendations"]])]
    if synthesis.get("open_questions"):
        body += [_h("Open questions"), _ul(synthesis["open_questions"])]
    if answers:
        body.append(_h("Data"))
        body += [{"type": "eclAnswer", "attrs": {"data": json.dumps(a, default=_plain)}} for a in answers]
    body.append(_p(""))
    return {"type": "doc", "content": body}


def _plain_text(doc: dict[str, Any]) -> str:
    out: list[str] = []

    def walk(n: Any) -> None:
        if isinstance(n, dict):
            if n.get("type") == "text":
                out.append(n.get("text", ""))
            for c in n.get("content") or []:
                walk(c)
            if n.get("type") in ("paragraph", "heading", "listItem"):
                out.append("\n")

    walk(doc)
    return "".join(out).strip()


def write_page(uid: str, title: str, synthesis: dict[str, Any], answers: list[dict[str, Any]], tenant_id: str | None = None) -> int:
    """A new page in the person's "My canvas" holding the report (the collab server builds its live
    document from this snapshot on first open)."""
    from . import canvas  # noqa: PLC0415

    canvas._ensure()
    sp = canvas.personal_space(uid)
    doc = page_doc(synthesis, answers)
    row = store._q("INSERT INTO page (space_id, title, snapshot, text, created_by, updated_by) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                   (sp["id"], title, json.dumps(doc), _plain_text(doc)[:200000], uid, uid), one=True)
    store._q("UPDATE space SET updated_at=now() WHERE id=%s", (sp["id"],))
    if tenant_id and store._q("SELECT 1 FROM information_schema.columns WHERE table_name='page' AND column_name='tenant_id'",
                              one=True):
        store._q("UPDATE page SET tenant_id=%s WHERE id=%s", (tenant_id, row["id"]))
    return row["id"]


# ---------------------------------------------------------------- the worker


def tick() -> int:
    """Run the queued tasks, one at a time (only the process holding the advisory lock runs them)."""
    _ensure()
    ran = 0
    with psycopg.connect(store._dsn("ecl_narrator"), autocommit=True) as conn:
        if not conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_KEY,)).fetchone()[0]:
            return 0
        try:
            # only the lock holder runs tasks: a task still running was cut off by a stopped process — back to Todo now
            reclaim()
            while not _stop.is_set():
                nxt = store._q("SELECT id, tenant_id FROM agent_task WHERE run_state='queued' ORDER BY updated_at LIMIT 1",
                               one=True)
                if not nxt:
                    break
                from auto_ontology.server import ai_budget  # noqa: PLC0415

                with ai_budget.for_tenant(nxt.get("tenant_id"), "other"):
                    run(nxt["id"])
                ran += 1
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))
    return ran


def reclaim() -> int:
    """Tasks a stopped process left running go back to Todo with the reason (call only while holding the lock)."""
    rows = store._q("UPDATE agent_task SET run_state='failed', status='todo', run_error='Interrupted: the service '"
                    "'restarted while it ran. Run it again.' WHERE run_state IN ('running','stopping') "
                    "RETURNING id, run_no") or []
    for t in rows:
        _event(t["id"], t["run_no"], "error", thought="Interrupted", ok=False)
    return len(rows)


def _loop() -> None:
    while not _stop.is_set():
        try:
            tick()
        except Exception:  # noqa: BLE001 — the loop must outlive a bad pass
            logger.exception("Agent task pass failed")
        _wake.wait(5)
        _wake.clear()


def start() -> None:
    """Start the task worker (from the app's lifespan only, never at import)."""
    global _started, _thread
    if _started or os.environ.get("ECL_AGENT_TASKS_WORKER", "1") == "0":
        return
    _started = True
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="ecl-agent-tasks", daemon=True)
    _thread.start()


def stop(timeout: float = 2.0) -> None:
    """Stop taking tasks at shutdown (a task in flight is reclaimed by the next lock holder)."""
    global _started, _thread
    _stop.set()
    _wake.set()
    if _thread is not None:
        _thread.join(timeout)
    _thread = None
    _started = False


# ---------------------------------------------------------------- HTTP


def _key(task_id: int) -> str:
    return f"Task {task_id}"


def _uid(request: Request) -> str:
    uid = request.headers.get(USER_HEADER)
    if not uid:
        raise HTTPException(401, "No user")
    return uid


def _who(request: Request) -> tuple[str, bool, tenancy.Tenant]:
    """The caller, whether they administer the workspace, and their organisation (403 without one)."""
    uid = _uid(request)
    return uid, _admin(request), workspace.tenant_of(uid)


def _admin(request: Request) -> bool:
    return request.headers.get(ADMIN_HEADER) == "1"


def _own(task_id: int, uid: str, admin: bool, t: tenancy.Tenant) -> dict[str, Any]:
    """The task, if it is of the caller's organisation and theirs (or they administer it); else 404."""
    _ensure()
    row = store._q("SELECT * FROM agent_task WHERE id=%s AND tenant_id=%s", (task_id, t.tenant_id), one=True)
    if not row or not (admin or row["created_by"] == uid or row["assignee"] == uid):
        raise HTTPException(404, "No such task")
    return row


def _tool_labels() -> dict[str, str]:
    """What each tool does, in words for every organisation."""
    return {**personal.TOOLS, "sql": "Read-only SQL: only in your own chat about the data, never in a task (ADR-14)"}


def _row(t: dict[str, Any]) -> dict[str, Any]:
    return {**t, "key": _key(t["id"]), "priority_label": PRIORITIES.get(t["priority"], "")}


def _people(t: tenancy.Tenant) -> list[dict[str, Any]]:
    """The colleagues a task can be assigned to: the people of the same organisation."""
    try:
        from . import canvas  # noqa: PLC0415

        return [{"id": p["id"], "name": p["name"], "email": p["email"]} for p in canvas.people()
                if workspace.tenant_id_of_user(p["id"]) == t.tenant_id]
    except Exception:  # noqa: BLE001
        return []


def _check_assignee(assignee: str, t: tenancy.Tenant) -> None:
    if assignee != "agent" and workspace.tenant_id_of_user(assignee) != t.tenant_id:
        raise HTTPException(400, "A task can be assigned to the agent or to a colleague in your organisation")


def _expected(t: tenancy.Tenant) -> dict | None:
    """How long an agent run usually takes: the median of the runs that reached review (start to finish),
    with how many runs it is based on. None until one has finished."""
    row = store._q("SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM finished_at - started_at)) AS s, "
                   "count(*) AS n FROM agent_task WHERE tenant_id=%s AND status IN ('in_review','done') "
                   "AND started_at IS NOT NULL AND finished_at > started_at", (t.tenant_id,), one=True)
    if not row or not row["n"]:
        return None
    return {"seconds": int(round(row["s"])), "runs": int(row["n"])}


@router.get("/agent-tasks")
async def list_tasks(request: Request, scope: Literal["mine", "agent", "all"] = "mine") -> dict:
    def go():
        uid, admin, t = _who(request)
        _ensure()
        if scope == "all" and admin:
            rows = store._q("SELECT * FROM agent_task WHERE tenant_id=%s ORDER BY priority = 0, priority, updated_at DESC",
                            (t.tenant_id,))
        else:
            rows = store._q("SELECT * FROM agent_task WHERE tenant_id=%s AND (created_by=%s OR assignee=%s) "
                            "ORDER BY priority = 0, priority, updated_at DESC", (t.tenant_id, uid, uid))
        if scope == "agent":
            rows = [r for r in rows if r["assignee"] == "agent"]
        counts = {s: sum(1 for r in rows if r["status"] == s) for s in STATUSES}
        return {"tasks": [_row(r) for r in rows], "counts": counts, "agent": _agent(uid, t),
                "tools": personal.tool_permissions(uid), "tool_labels": _tool_labels(), "people": _people(t),
                "me": uid, "is_admin": admin, "expected": _expected(t)}

    return _jsonable(await run_in_threadpool(go))


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=8000)
    status: Literal["backlog", "todo", "in_progress", "in_review", "done", "canceled"] = "todo"
    priority: int = Field(default=0, ge=0, le=4)
    labels: list[str] = Field(default_factory=list, max_length=8)
    assignee: str = Field(default="agent", max_length=200)
    start: bool = False


@router.post("/agent-tasks")
async def create_task(body: TaskIn, request: Request) -> dict:
    def go():
        uid, _, t = _who(request)
        _ensure()
        _check_assignee(body.assignee, t)
        labels = [x.strip()[:40] for x in body.labels if x.strip()][:8]
        start = body.start and body.assignee == "agent"
        row = store._q("INSERT INTO agent_task (title, description, status, priority, labels, assignee, created_by, run_state, tenant_id) "
                       "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
                       (body.title.strip(), body.description, "in_progress" if start else body.status, body.priority, labels,
                        body.assignee, uid, "queued" if start else "idle", t.tenant_id), one=True)
        _event(row["id"], 0, "system", actor=uid, thought="Created the task" + (" and handed it to the agent" if start else ""))
        if start:
            _wake.set()
        return _row(row)

    return _jsonable(await run_in_threadpool(go))


@router.get("/agent-tasks/{task_id}")
async def get_task(task_id: int, request: Request) -> dict:
    def go():
        uid, admin, org = _who(request)
        t = _own(task_id, uid, admin, org)
        tid = org.tenant_id
        events = store._q("SELECT * FROM agent_task_event WHERE task_id=%s AND tenant_id=%s ORDER BY id", (task_id, tid))
        dels = store._q("SELECT id, task_id, run_no, kind, title, created_at, CASE WHEN kind='dashboard_report' "
                        "THEN jsonb_build_object('headline', coalesce(payload->>'headline', payload->'summary'->>'headline'), "
                        "'as_of', coalesce(payload->>'as_of', payload->'meta'->>'as_of')) "
                        "ELSE payload END AS payload FROM agent_task_deliverable WHERE task_id=%s AND tenant_id=%s ORDER BY id",
                        (task_id, tid))
        drafts = store._q("SELECT * FROM agent_email_draft WHERE task_id=%s AND tenant_id=%s ORDER BY id", (task_id, tid))
        latest = max([d["run_no"] for d in dels] + [0])
        for d in dels:
            d["current"] = d["run_no"] == latest
        for d in drafts:
            d["current"] = d["run_no"] == latest
        return {"task": _row(t), "events": events, "deliverables": dels, "drafts": drafts,
                "agent": _agent(t["created_by"], org), "tools": personal.tool_permissions(t["created_by"]),
                "tool_labels": _tool_labels(), "expected": _expected(org)}

    return _jsonable(await run_in_threadpool(go))


class TaskPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=8000)
    status: Literal["backlog", "todo", "in_progress", "in_review", "done", "canceled"] | None = None
    priority: int | None = Field(default=None, ge=0, le=4)
    labels: list[str] | None = None
    assignee: str | None = Field(default=None, max_length=200)


@router.patch("/agent-tasks/{task_id}")
async def patch_task(task_id: int, body: TaskPatch, request: Request) -> dict:
    def go():
        uid, admin, org = _who(request)
        t = _own(task_id, uid, admin, org)
        if body.assignee is not None:
            _check_assignee(body.assignee, org)
        sets, args, notes = [], [], []
        for col in ("title", "description", "status", "priority", "assignee"):
            v = getattr(body, col)
            if v is not None and v != t[col]:
                sets.append(f"{col}=%s")
                args.append(v)
                if col in ("status", "priority", "assignee"):
                    notes.append(f"{col} → {PRIORITIES.get(v, v) if col == 'priority' else v}")
        if body.labels is not None:
            sets.append("labels=%s")
            args.append([x.strip()[:40] for x in body.labels if x.strip()][:8])
        if body.status in ("done", "canceled", "backlog") and t["run_state"] in ("queued", "running"):
            raise HTTPException(409, "Stop the agent's run first")
        if sets:
            row = store._q(f"UPDATE agent_task SET {', '.join(sets)}, updated_at=now() WHERE id=%s RETURNING *", (*args, task_id), one=True)
            if notes:
                _event(task_id, t["run_no"], "system", actor=uid, thought="Changed " + ", ".join(notes))
            return _row(row)
        return _row(t)

    return _jsonable(await run_in_threadpool(go))


@router.delete("/agent-tasks/{task_id}")
async def delete_task(task_id: int, request: Request) -> dict:
    def go():
        uid, admin, org = _who(request)
        t = _own(task_id, uid, admin, org)
        if t["created_by"] != uid and not admin:
            raise HTTPException(403, "Only the person who made the task deletes it")
        if t["run_state"] in ("queued", "running"):
            raise HTTPException(409, "Stop the agent's run first")
        store._q("DELETE FROM agent_task WHERE id=%s", (task_id,))
        return {"deleted": task_id}

    return await run_in_threadpool(go)


@router.post("/agent-tasks/{task_id}/run")
async def run_task(task_id: int, request: Request) -> dict:
    def go():
        uid, admin, org = _who(request)
        t = _own(task_id, uid, admin, org)
        if t["run_state"] in ("queued", "running", "stopping"):
            raise HTTPException(409, "The agent is already on it")
        row = store._q("UPDATE agent_task SET assignee='agent', status='in_progress', run_state='queued', run_error='', updated_at=now() "
                       "WHERE id=%s RETURNING *", (task_id,), one=True)
        _event(task_id, t["run_no"], "system", actor=uid, thought="Handed to the agent")
        _wake.set()
        return _row(row)

    return _jsonable(await run_in_threadpool(go))


@router.post("/agent-tasks/{task_id}/stop")
async def stop_task(task_id: int, request: Request) -> dict:
    def go():
        uid, admin, org = _who(request)
        t = _own(task_id, uid, admin, org)
        if t["run_state"] == "queued":
            row = store._q("UPDATE agent_task SET run_state='idle', status='todo', updated_at=now() WHERE id=%s RETURNING *", (task_id,), one=True)
            _event(task_id, t["run_no"], "status", actor=uid, thought="Taken off the agent's queue")
            return _row(row)
        if t["run_state"] != "running":
            raise HTTPException(409, "The agent is not running this task")
        row = store._q("UPDATE agent_task SET run_state='stopping', updated_at=now() WHERE id=%s RETURNING *", (task_id,), one=True)
        _event(task_id, t["run_no"], "system", actor=uid, thought="Asked the agent to stop after this step")
        return _row(row)

    return _jsonable(await run_in_threadpool(go))


@router.post("/agent-tasks/{task_id}/approve")
async def approve_task(task_id: int, request: Request) -> dict:
    def go():
        uid, admin, org = _who(request)
        t = _own(task_id, uid, admin, org)
        if t["status"] != "in_review":
            raise HTTPException(409, "Only a task in review can be approved")
        row = store._q("UPDATE agent_task SET status='done', updated_at=now() WHERE id=%s RETURNING *", (task_id,), one=True)
        _event(task_id, t["run_no"], "status", actor=uid, thought="Approved")
        return _row(row)

    return _jsonable(await run_in_threadpool(go))


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


@router.post("/agent-tasks/{task_id}/changes")
async def request_changes(task_id: int, body: CommentIn, request: Request) -> dict:
    def go():
        uid, admin, org = _who(request)
        t = _own(task_id, uid, admin, org)
        if t["status"] != "in_review":
            raise HTTPException(409, "Changes can be requested on a task in review")
        row = store._q("UPDATE agent_task SET change_request=%s, status='in_progress', run_state='queued', updated_at=now() "
                       "WHERE id=%s RETURNING *", (body.body.strip(), task_id), one=True)
        _event(task_id, t["run_no"], "comment", actor=uid, thought="Requested changes", output=body.body.strip())
        _wake.set()
        return _row(row)

    return _jsonable(await run_in_threadpool(go))


@router.post("/agent-tasks/{task_id}/comments")
async def add_comment(task_id: int, body: CommentIn, request: Request) -> dict:
    def go():
        uid, admin, org = _who(request)
        t = _own(task_id, uid, admin, org)
        _event(task_id, t["run_no"], "comment", actor=uid, output=body.body.strip())
        return {"ok": True}

    return await run_in_threadpool(go)


@router.get("/agent-tasks/{task_id}/synthesis")
async def task_synthesis(task_id: int, request: Request, format: Literal["docx", "pptx", "xlsx"] = "docx",
                         lang: Literal["en", "ar"] = "en") -> dict:
    """What the Word / PowerPoint / Excel of the task's report shows (the same shape as a canvas synthesis)."""
    def go():
        from . import synth  # noqa: PLC0415

        uid, admin, org = _who(request)
        t = _own(task_id, uid, admin, org)
        d = store._q("SELECT * FROM agent_task_deliverable WHERE task_id=%s AND tenant_id=%s AND kind='report' "
                     "ORDER BY id DESC LIMIT 1", (task_id, org.tenant_id), one=True)
        if not d:
            raise HTTPException(404, "This task has no report yet")
        pl = d["payload"]
        if not pl.get("files"):
            raise HTTPException(403, "Files were not allowed for this task (the agent's report permission was off)")
        owner = t["created_by"]
        money = synth._currency(owner)
        try:
            pref = personal.chart_preference(owner)
        except Exception:  # noqa: BLE001
            pref = None
        answers = [synth.shape(a, money, pref) for a in pl.get("answers", [])]
        syn = (pl.get("synthesis") or {}).get(lang)
        if syn is None and format in ("docx", "pptx"):
            ev, allowed = synth.evidence(answers, pl.get("notes", ""), money)
            out, attempts, model = synth._write(personal.skill_text(owner, "report"), lang,
                                                f"{_key(task_id)}: {t['title']}. Organisation: {workspace.brief(org)}.",
                                                ev, allowed, money, tenant=org)
            misses = synth.ungrounded(synth._all_text(out), allowed)
            n = len(answers)
            syn = {"title": out.title, "headline": out.headline, "bullets": out.bullets[:3],
                   "sections": [{"heading": s.heading, "answers": [i for i in s.answers if 1 <= i <= n],
                                 "paragraphs": s.paragraphs[:2], "takeaway": s.takeaway} for s in out.sections[:6]],
                   "recommendations": [r.model_dump() for r in out.recommendations[:5]], "open_questions": out.open_questions[:4],
                   "grounding": {"grounded": not misses, "ungrounded_numbers": misses, "attempts": attempts},
                   "model": model, "stored": False}
            pl.setdefault("synthesis", {})[lang] = syn
            store._q("UPDATE agent_task_deliverable SET payload=%s WHERE id=%s", (json.dumps(pl), d["id"]))
        if syn is None:  # Excel without a written version in this language: the English one, or none
            syn = next(iter((pl.get("synthesis") or {}).values()), None)
        result = {
            "format": format, "lang": lang,
            "page": {"id": task_id, "title": (syn or {}).get("title") or t["title"], "space_name": "Tasks",
                     "updated_at": str(d["created_at"])},
            "money": {"currency": money.currency, "rate": money.rate, "symbol": money.symbol, "source": money.source, "note": money.note},
            "meta": {"bank": synth.BANK(tenant=org), "generated_at": datetime.now(timezone.utc).isoformat(),
                     "generated_label": date.today().strftime("%-d %b %Y"), "answers": len(answers),
                     "skill_custom": personal.skill_hash(owner, "report") != "", "applied_preference": None},
            "labels": {**synth.LABELS, "saved_answers": "Queries the agent ran", "saved_answer": "Query",
                       "method_text": "Every figure comes from the queries the agent ran for this task. The text was checked so that "
                                      "each number in it appears in those results."},
            "answers": answers, "notes": pl.get("notes", ""), "synthesis": syn,
        }
        if lang == "ar":
            synth._to_arabic(result, owner)
        return result

    return _jsonable(await run_in_threadpool(go))


@router.get("/agent-tasks/deliverables/{deliverable_id}")
async def get_deliverable(deliverable_id: int, request: Request) -> dict:
    def go():
        uid, admin, org = _who(request)
        _ensure()
        d = store._q("SELECT * FROM agent_task_deliverable WHERE id=%s AND tenant_id=%s", (deliverable_id, org.tenant_id), one=True)
        if not d:
            raise HTTPException(404, "No such deliverable")
        _own(d["task_id"], uid, admin, org)
        return d

    return _jsonable(await run_in_threadpool(go))
