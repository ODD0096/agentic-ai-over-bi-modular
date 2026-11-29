"""The Chief of Staff's team: functional agents it calls for a complex question (product owner, 19 Nov 2026).

Each agent is a small Deep Agents run with its own instructions and a subset of the gateway tools — reads only. The
Chief of Staff (the lead) picks the agents, gives each a task and two to four sub-tasks, lets them work in parallel,
and compiles their answers. Drafts and questions to the person stay with the lead, so every Keep / Discard and every
interview goes through the one approval path.

What an organisation may change (Admin → Agents, the Agent Studio): each agent on or off, how many may work at once
(``sidekick.max_subagents``), and per agent its skills (at most five from the library; by default its module's), its
tools (a subset of its own: narrowed, never extended) and instructions of its own added to its brief
(``team.<id>.skills`` / ``.tools`` / ``.instructions``; ``effective``). Everything else here is shown as it is.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from typing import Any

# the tools of the ToolKit (sidekick.tools) by method name, with the capability each reaches and what it may touch
TOOL_RIGHTS: dict[str, dict[str, str]] = {
    "query_data": {"capability": "data.sql_read", "action": "read", "data": "the organisation's warehouse, catalogued schemas only, read-only"},
    "look_up_definitions": {"capability": "ontology.search", "action": "read", "data": "tables, columns and business terms"},
    "read_metrics": {"capability": "metric.read", "action": "read", "data": "registered metric definitions"},
    "read_forecast": {"capability": "forecast.read", "action": "read", "data": "approved forecasts"},
    "read_variance": {"capability": "variance.read", "action": "read", "data": "the FP&A cockpit's variances, as the dashboard shows them"},
    "what_if": {"capability": "scenario.preview", "action": "read", "data": "the driver model; nothing saved, audited"},
    "read_plan": {"capability": "fpa.plan.read", "action": "read", "data": "the three-statement plan, for the person's FP&A scope"},
    "read_brain": {"capability": "brain.read", "action": "read", "data": "certified Company Brain facts, for the person's access"},
    "search_documents": {"capability": "knowledge.search", "action": "read", "data": "documents the person may open"},
    "open_passage": {"capability": "knowledge.fetch_evidence", "action": "read", "data": "one passage, access checked again"},
    "search_web": {"capability": "web.search", "action": "read", "data": "public web, external, never organisation figures"},
    "recall_memories": {"capability": "memory.read", "action": "read", "data": "the person's and the organisation's memories"},
}


@dataclass(frozen=True)
class Member:
    id: str
    name: str
    module: str
    module_title: str
    figure: str  # the avatar the app draws (frontend AGENT_FIGURES; the Chief of Staff itself is "salma")
    role: str
    instructions: str
    tools: tuple[str, ...]
    skills: tuple[str, ...] = ()
    examples: tuple[str, ...] = field(default_factory=tuple)
    model: str | None = None  # a module agent's own model (its registry entry); a team agent's is set in Admin

    def public(self) -> dict[str, Any]:
        out = asdict(self)
        out["tools"] = [{"name": t, **TOOL_RIGHTS[t]} for t in self.tools]
        # where the Agent Store lists it: the catalogue module and feature (feature code; None: across the module)
        out["store_module"], out["store_feature"] = store_place(self.id)
        out["action_rights"] = "read only: it never creates, approves, publishes or changes a figure"
        out["data_rights"] = sorted({TOOL_RIGHTS[t]["data"] for t in self.tools})
        return out


_FPA, _FPA_T = "budgeting_fpa", "Budgeting & FP&A"
_DATA, _DATA_T = "data", "Data"

# The Agent Store's place of each working team agent (owner, 20 Nov 2026: one agent per feature): the module and the
# feature whose ``agent`` it is in modules/budgeting_fpa/module.yaml (features); a team agent no feature names works
# across Budgeting & FP&A (Mariam's data and configuration, Nour's management reporting).
ACROSS = {"data_config", "management_reporting"}


def store_place(member_id: str) -> tuple[str | None, str | None]:
    try:
        from modules._platform import registry  # noqa: PLC0415

        m = registry.get(_FPA)
        for f in (m.manifest.get("features") if m else None) or []:
            if f.get("agent") == member_id:
                return _FPA, str(f.get("code"))
    except Exception:  # noqa: BLE001 — without the registry the agent is listed across the module
        pass
    return (_FPA, None) if member_id in ACROSS or member_id in {x.id for x in TEAM} else (None, None)


# kept for callers that read the places as a mapping
def _places() -> dict[str, tuple[str | None, str | None]]:
    return {m.id: store_place(m.id) for m in TEAM}

TEAM: tuple[Member, ...] = (
    Member("data_config", "Data & Configuration Agent", _DATA, _DATA_T, "mariam",
           "Finds the right tables, definitions and baselines and loads the figures the others need.",
           "You load data. Find the tables and terms first, then read exactly the figures asked, with their period and "
           "unit. Prefer the series table a dashboard uses over raw postings; when two tables could hold the figure, say "
           "which you used and why. Reconcile: the parts add up to the total you report. Name the table of every "
           "figure. Never estimate a figure.",
           ("look_up_definitions", "read_metrics", "query_data"),
           examples=("Load the latest estimate by segment", "Check the baseline reconciles to the dashboard")),
    Member("planning_forecasting", "Planning & Forecasting Agent", _FPA, _FPA_T, "noura",
           "Reads the approved forecasts and plans and recalculates the year with new assumptions.",
           "You work on forecasts and plans. Read the approved forecast first; say whether a figure is official or "
           "exploratory, with its run, as-of date, band and approver. Compare the forecast with actuals to date and "
           "the run rate, and say whether the gap is inside the band. Recalculate only with the driver model; the "
           "new assumptions are the person's, say so.",
           ("read_forecast", "read_plan", "what_if", "query_data", "look_up_definitions"),
           examples=("Recalculate Q4 EBITDA", "Roll the change into the full year")),
    Member("scenario_planning", "Scenario Planning Agent", _FPA, _FPA_T, "youssef",
           "Builds what-if scenarios on the driver model and shows what moves.",
           "You build scenarios. Read the baseline first (every driver with its last value and history range), then "
           "run the what-if with the drivers from the person's question — say so. Report the change against the "
           "baseline line by line, and flag a driver value outside its history range. Never save a scenario: it is a "
           "preview.",
           ("what_if", "read_forecast", "look_up_definitions"),
           examples=("Set Brent to USD 65 for Q4", "Flow the price into upstream")),
    Member("variance_commentary", "Variance & Commentary Agent", _FPA, _FPA_T, "aisha",
           "Explains variances against budget and forecast and drafts the commentary.",
           "You explain variances. Take every variance from read_variance: the dashboard's own figures, with the "
           "comparison's plan version and coverage; never compute a variance yourself, and say \"no forecast\" where it "
           "says so. Name the plan version and its status whenever you cite a comparison (a working forecast is a "
           "draft, not an approved one). An explanation is accepted only when read_variance lists it as an accepted "
           "variance (gate G1); an open case is a draft and you say so. You may draft commentary for a person to use; "
           "you never accept a case. Give the gap, its sign for that line (favourable or unfavourable) and split it by segment and by "
           "driver (price, volume, cost) as far as the result goes; the parts must add up to the gap. Rank by size and "
           "name what is material. Quote existing commentary and documents as written. Every number with its row.",
           ("read_variance", "query_data", "look_up_definitions", "search_documents", "open_passage"),
           examples=("Split the gap by segment", "Separate the price effect")),
    Member("budget_control", "Budget Control Agent", _FPA, _FPA_T, "faisal",
           "Watches budgets, commitments and capex against plan and flags what will run out.",
           "You control budgets. Per budget line: approved, actual, committed and what is left; the burn rate to date "
           "and the month it runs out at that rate. Flag every line that runs out before year end, largest shortfall "
           "first, with the numbers from the data and the arithmetic shown.",
           ("query_data", "look_up_definitions", "read_metrics"),
           examples=("Which budgets run out before year end", "Capex ahead of progress")),
    Member("management_reporting", "Management Reporting Agent", _FPA, _FPA_T, "nour",
           "Turns the findings into a management summary with the market context.",
           "You write for management: the headline first, then the three facts that carry it, then the risk and the "
           "decision it asks for. Every figure with its table. Market context from the web is external and named as "
           "such, with its source; it is never a figure of the organisation.",
           ("query_data", "read_forecast", "search_documents", "search_web", "recall_memories"),
           examples=("Write the executive summary", "Add the market context")),
)

BY_ID = {m.id: m for m in TEAM}


def enabled(settings: dict[str, Any], tenant_id: str | None = None, user_id: str | None = None) -> list[Member]:
    """The team agents the Chief of Staff may call: switched on, and (with *tenant_id*) not the agent of a feature the
    organisation switched off (Admin → Modules, module.yaml features)."""
    off: set[str] = set()
    if tenant_id:
        try:
            from auto_ontology.server.packs import admin  # noqa: PLC0415

            off = admin.agents_off(tenant_id)
        except Exception:  # noqa: BLE001 — a setting that cannot be read switches nothing off
            off = set()
    denied: set[str] = set()
    if tenant_id and user_id:
        # the agents of a module this person was not given (Admin → Modules → Access)
        try:
            from auto_ontology.server.packs import admin  # noqa: PLC0415

            denied = admin.modules_denied(tenant_id, user_id)
        except Exception:  # noqa: BLE001 — fail closed below: every module agent is left out
            denied = {m.module for m in TEAM}
    return [effective(m, settings) for m in TEAM
            if settings.get(f"team.{m.id}", True) and m.id not in off and m.module not in denied]


def effective(m: Member, settings: dict[str, Any]) -> Member:
    """The agent as the organisation set it: its tools narrowed to the chosen subset (never extended), its skills the
    chosen ones (else its module's), the organisation's instructions after its own."""
    from auto_ontology.harness.sidekick.runtime import tools_off  # noqa: PLC0415

    tools = [t for t in settings.get(f"team.{m.id}.tools") or [] if t in m.tools] or list(m.tools)
    # a plugin switched off for this agent takes its tools away (runtime.PLUGIN_TOOLS)
    off = tools_off(m.id, settings)
    tools = [t for t in tools if t not in off]
    skills = list(settings.get(f"team.{m.id}.skills") or []) or _skills().get(m.module, [])
    extra = str(settings.get(f"team.{m.id}.instructions") or "").strip()
    return replace(
        m,
        tools=tuple(tools),
        skills=tuple(skills),
        instructions=f"{m.instructions}\n\nYour organisation's own instructions: {extra}" if extra else m.instructions,
    )


# --------------------------------------------------------------------------- the agents of the modules switched on
# owner, 19 Nov 2026: the Chief of Staff "calls all the other agents depending on the module activated". A module agent
# (modules/<m>/agents/*.yaml, agents_registry) joins the team for an organisation that has its module: its role is its
# brief, its own tools become the harness's read tools that do the same work through the gateway (below), and the
# writing tools of its module flow (a decision package, an analysis note) stay with the Chief of Staff, who drafts.
MODULE_TOOLS: dict[str, tuple[str, ...]] = {
    "tile_rows": ("look_up_definitions", "query_data", "read_metrics"),
    "dashboard_facts": ("read_variance", "look_up_definitions", "query_data", "read_metrics"),
    "fpa_facts": ("look_up_definitions", "query_data", "read_metrics"),
    "organisation_facts": ("look_up_definitions", "query_data", "read_metrics"),
    "peer_facts": ("look_up_definitions", "query_data"),
    "approved_forecasts": ("read_forecast",),
    "planner_whatif": ("what_if", "read_forecast"),
    "documents": ("search_documents", "open_passage"),
    "saved_answers": ("search_documents", "open_passage"),
}
_MODULE_FIGURES = ("rashid", "omar", "khalid")  # the figures the team does not use (frontend AGENT_FIGURES)


def module_members(module_ids: tuple[str, ...] | list[str]) -> list[Member]:
    """The callable agents of these modules: active, with at least one tool the harness can give them."""
    if not module_ids:
        return []
    try:
        from auto_ontology.server import agents_registry as reg  # noqa: PLC0415

        defs = reg.module_agents(tuple(module_ids))
    except Exception:  # noqa: BLE001 — no registry: the team is the six
        return []
    skills = _skills()
    out: list[Member] = []
    for a in defs:
        names = [str(t.get("name") if isinstance(t, dict) else t) for t in a.tools]
        tools = tuple(dict.fromkeys(x for n in names for x in MODULE_TOOLS.get(n, ())))
        if a.status != "active" or not tools:
            continue
        title, _, what = a.name.rpartition(" — ")  # "<module title> — <its name>" (agents_registry.module_agents)
        title = title or a.scope
        role = " ".join(str(a.purpose).split()).rstrip(".")
        out.append(Member(
            a.id, f"{(what or a.id.split('.')[-1]).capitalize()} ({title})", a.scope, title,
            # the person its yaml declares (agents_registry.module_roster: one unique person per agent)
            a.figure or _MODULE_FIGURES[sum(map(ord, a.id)) % len(_MODULE_FIGURES)], role,
            f"You are the {title} module's own agent: {role}. Work on your module's subject only, from your tools' "
            "results; say what your module's data does not hold.",
            tools, tuple(skills.get(a.scope, [])), model=a.model))
    return out


def roster(members: list[Member]) -> str:
    """The module agents as the lead's instructions name them (added to its system prompt)."""
    if not members:
        return ""
    lines = "\n".join(f"- {m.id}: {m.role} ({m.module_title})" for m in members)
    return ("\n\nThe agents of the modules your organisation has switched on are also on your team. Call them with "
            "call_agents by their id, like the others, when the question is about their module:\n" + lines)


def skill_names() -> set[str]:
    """The names of the library's built-in skills an agent may be given."""
    return set(skill_texts())


def skill_texts() -> dict[str, str]:
    """Every built-in skill of the library by name, with its text (what a team agent is told to follow)."""
    try:
        from auto_ontology.server.packs.library import _builtin_skills  # noqa: PLC0415

        return {str(s["name"]): str(s.get("body") or "") for s in _builtin_skills().values()}
    except Exception:  # noqa: BLE001
        return {}


# --------------------------------------------------------------------------- Admin → Agents (per module, pop-up)

LEAD = {
    "id": "chief_of_staff", "name": "Chief of Staff", "module": "chat", "module_title": "Chief of Staff", "figure": "salma",
    "role": "Understands the question, asks when it is unclear, picks the agents, briefs them, checks and compiles the "
            "answer; makes drafts the person keeps or discards.",
    "tools": [{"name": n, **TOOL_RIGHTS[n]} for n in TOOL_RIGHTS] + [
        {"name": "call_agents", "capability": "team", "action": "read", "data": "the team's findings"},
        {"name": "ask_user", "capability": "interview", "action": "read", "data": "the person's answer"},
        {"name": "draft_task / draft_dashboard / remember / draft_document", "capability": "sidekick.propose",
         "action": "propose", "data": "a draft the person keeps or discards"}],
    "action_rights": "reads and proposes drafts; creates nothing until the person presses Keep",
}


def admin_view(tenant_id: str, settings: dict[str, Any], modules: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """Every agent of the Chief of Staff's team for Admin: what it is, may do and may read, its model, its runs, tokens
    and estimated cost over 30 days, and the person's feedback on the answers it worked on."""
    from auto_ontology.harness.sidekick import agent as lead_agent  # noqa: PLC0415
    from auto_ontology.harness.sidekick import runtime  # noqa: PLC0415

    stats = _stats(tenant_id)
    feedback = _feedback(tenant_id)
    skills = _skills()
    rows: list[dict[str, Any]] = []
    instructions = lead_agent.SYSTEM.format(org="your organisation", lang="the person's language",
                                            agents=int(settings.get("sidekick.max_subagents", 2)))
    lead = {**LEAD, "instructions": instructions, "examples": [], "skills": skills.get("chat", []),
            "data_rights": sorted({t["data"] for t in LEAD["tools"]}), "enabled": bool(settings.get("sidekick.enabled")),
            "editable": {"runtime": runtime.editable(runtime.LEAD_ID, list(TOOL_RIGHTS), settings, tenant_id),
                         "module_agents": bool(settings.get("sidekick.module_agents", True))},
            # the module agents it calls for this organisation (its modules switched on), with the tools they get
            "module_agents": [{"id": m.id, "name": m.name, "module_title": m.module_title, "role": m.role,
                               "tools": list(m.tools), "model": m.model}
                              for m in (module_members(modules) if settings.get("sidekick.module_agents", True) else [])]}
    from auto_ontology.harness.sidekick.crew import TEAM_RULES  # noqa: PLC0415 — what each agent is told besides its own

    members = []
    for m in TEAM:
        e = effective(m, settings)
        members.append((e.public() | {
            "instructions": f"{e.instructions}\n\n{TEAM_RULES}",
            "skills": list(e.skills),
            "enabled": bool(settings.get(f"team.{m.id}", True)),
            # what an administrator may change, its defaults and what the organisation set (the Agent Studio's edit)
            "editable": {
                "skills": list(settings.get(f"team.{m.id}.skills") or []),
                "default_skills": skills.get(m.module, []),
                "tools": list(settings.get(f"team.{m.id}.tools") or []),
                "own_tools": list(m.tools),
                "instructions": str(settings.get(f"team.{m.id}.instructions") or ""),
                "runtime": runtime.editable(m.id, m.tools, settings, tenant_id),
            },
        }, f"cos.{m.id}"))
    for entry, aid in [(lead, "cos.chief_of_staff")] + members:
        s = stats.get(aid, {})
        entry = {**entry, "model": runtime.model_label(entry["id"], settings),
                 "runs_30d": s.get("runs", 0), "tokens_30d": s.get("tokens", 0), "tokens_estimated": True,
                 "cost_30d_usd": s.get("cost"), "feedback": feedback.get(entry["id"], {"up": 0, "down": 0, "comments": []})}
        rows.append(entry)
    return rows


def _stats(tenant_id: str) -> dict[str, dict[str, Any]]:
    try:
        from auto_ontology.server import agents_registry as reg  # noqa: PLC0415
        from auto_ontology.server.ai_budget import _cost  # noqa: PLC0415

        with reg.STORE._conn() as c:  # noqa: SLF001 — the registry's own connection
            rows = c.execute(
                "SELECT agent_id, count(*) AS runs, coalesce(sum(input_tokens),0) AS tin, coalesce(sum(output_tokens),0) AS tout "
                "FROM ai_agent_run "
                "WHERE tenant_id=%s AND agent_id LIKE 'cos.%%' AND started_at > now() - interval '30 days' GROUP BY 1",
                (tenant_id,),
            ).fetchall()
        vals = [(r["agent_id"], r["runs"], r["tin"], r["tout"]) if isinstance(r, dict) else tuple(r) for r in rows]
        return {a: {"runs": int(n), "tokens": int(i) + int(o), "cost": round(_cost(int(i), int(o)), 2)} for a, n, i, o in vals}
    except Exception:  # noqa: BLE001 — Admin shows zeros rather than failing
        return {}


def _feedback(tenant_id: str) -> dict[str, dict[str, Any]]:
    """Thumbs on the answers each agent worked on (answer_rating joined to the saved team of the answer)."""
    try:
        import psycopg  # noqa: PLC0415

        from auto_ontology.harness.rag import store  # noqa: PLC0415
        from auto_ontology.server.ecl_dashboard import store as ecl_store  # noqa: PLC0415

        from auto_ontology.server.chat.sidekick_chat import _info_store  # noqa: PLC0415

        _info_store()
        with store.connect() as c:
            msgs = c.execute(store.sql.SQL("SELECT message_id, info FROM {} WHERE created_at > now() - interval '90 days'")
                             .format(store.q("sidekick_message"))).fetchall()
        agents_of: dict[str, list[str]] = {}
        for mid, info in msgs:
            ids = ["chief_of_staff"] + [a.get("id") for a in (info or {}).get("team") or []]
            agents_of[mid] = [i for i in ids if i]
        if not agents_of:
            return {}
        with psycopg.connect(ecl_store._dsn("ecl_narrator"), connect_timeout=3) as c:  # noqa: SLF001
            ratings = c.execute(
                "SELECT message_id, thumb, comment FROM answer_rating WHERE tenant_id=%s AND message_id = ANY(%s)",
                (tenant_id, list(agents_of)),
            ).fetchall()
        out: dict[str, dict[str, Any]] = {}
        for mid, thumb, comment in ratings:
            for aid in agents_of.get(mid, []):
                f = out.setdefault(aid, {"up": 0, "down": 0, "comments": []})
                f["up" if thumb == "up" else "down"] += 1 if thumb in ("up", "down") else 0
                if comment and len(f["comments"]) < 5:
                    f["comments"].append(str(comment)[:200])
        return out
    except Exception:  # noqa: BLE001
        return {}


def _skills() -> dict[str, list[str]]:
    try:
        from auto_ontology.server.packs.library import _builtin_skills  # noqa: PLC0415

        out: dict[str, list[str]] = {}
        for ref, s in _builtin_skills().items():
            parts = ref.split(":")
            if len(parts) == 3 and parts[0] == "builtin" and parts[1] not in ("report", "format"):
                out.setdefault(parts[1], []).append(s["name"])
        return out
    except Exception:  # noqa: BLE001
        return {}
