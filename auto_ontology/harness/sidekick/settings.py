"""The Sidekick's settings per organisation, managed in Admin (ADR-21 §9).

Every behaviour of the Sidekick and its tools has a setting here; nothing it does is configured only in code. A tool's
on/off switch stays in Admin → Tools (``org_tool_setting``, ``cap:<capability>``, read by the gateway); the values here
are the limits and choices around it. A change needs an administrator of the organisation and a reason, and is
written to the organisation's admin audit (``org_admin_audit``).
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Literal

Kind = Literal["bool", "int", "choice", "list", "text"]


@dataclass(frozen=True)
class Setting:
    key: str
    group: str
    kind: Kind
    default: Any
    title: dict[str, str]
    lo: int | None = None
    hi: int | None = None
    choices: tuple[str, ...] = ()
    enforced: bool = True  # False: shown in Admin, takes effect when its tool is built
    detail: dict[str, str] = field(default_factory=dict)


def _t(en: str, nl: str) -> dict[str, str]:
    return {"en": en, "nl": nl}


CATALOGUE: tuple[Setting, ...] = (
    # --- the Sidekick itself (Admin → Agents)
    Setting("sidekick.enabled", "agent", "bool", False, _t("Chief of Staff on", "Chief of Staff aan")),
    Setting("sidekick.investigation", "agent", "bool", True, _t("Investigation mode allowed", "Onderzoeksmodus toegestaan")),
    Setting("sidekick.max_steps", "agent", "int", 12, _t("Max tool steps per run", "Max. stappen per run"), 1, 60),
    # a team agent's own limit (owner, 20 Nov 2026): its method takes more reads than the lead's own steps, and at 12 a
    # variance agent stopped before it had read the budget
    Setting("team.max_steps", "agent", "int", 20, _t("Max tool steps per team agent", "Max. stappen per teamagent"), 1, 60),
    # two by default (product owner, 19 Nov 2026): four at once through the one model proxy ran past its timeout
    Setting("sidekick.max_subagents", "agent", "int", 2, _t("Agents working at once", "Agents tegelijk aan het werk"), 0, 6),
    Setting("sidekick.max_minutes", "agent", "int", 4, _t("Max minutes per run", "Max. minuten per run"), 1, 30),
    # review, 19 Nov 2026: one slow team agent held the whole answer; past this the lead goes on with what it finished
    # owner, 20 Nov 2026: the answer is checked before it is sent (figures in code; a short judge on team answers)
    Setting("sidekick.precheck", "agent", "bool", True, _t("Check the answer before sending it",
                                                           "Antwoord controleren voor het verzenden")),
    # Harness V3.1 H3 (FF-H3-01): a certified figure is read directly, a governed process is pointed to its Workspace
    Setting("sidekick.direct_mode", "agent", "bool", True, _t("Answer certified-figure questions directly (no agent)",
                                                              "Vragen naar gecertificeerde cijfers direct beantwoorden "
                                                              "(geen agent)")),
    Setting("sidekick.agent_seconds", "agent", "int", 300, _t("Max seconds per team agent", "Max. seconden per teamagent"),
            30, 900),
    Setting("sidekick.effort", "agent", "choice", "medium", _t("Model effort", "Inspanning model"), choices=("low", "medium", "high")),
    # owner, 19 Nov 2026: the Chief of Staff calls the agents of the modules switched on for the organisation
    Setting("sidekick.module_agents", "agent", "bool", True, _t("Call the agents of the modules switched on",
                                                               "De agents van de ingeschakelde modules inzetten")),
    Setting("sidekick.audit_days", "agent", "int", 365, _t("Keep run audit (days)", "Audit bewaren (dagen)"), 30, 3650),
    # --- interview (ask_user)
    Setting("interview.enabled", "agent", "bool", True, _t("Ask when the question is unclear", "Vragen bij onduidelijkheid")),
    Setting("interview.choices", "agent", "int", 4, _t("Multiple-choice answers per question", "Meerkeuze-antwoorden per vraag"), 0, 6),
    Setting("interview.max_questions", "agent", "int", 2, _t("Max questions per run", "Max. vragen per run"), 0, 5),
    Setting("interview.before_propose", "agent", "bool", True, _t("Always ask before a draft with an unclear owner", "Altijd vragen vóór een concept met onduidelijke eigenaar")),
    # --- data and metrics
    Setting("data.registered_metrics_only", "data", "bool", False, _t("Registered metrics only", "Alleen geregistreerde metrics")),
    Setting("data.calls_per_turn", "data", "int", 24, _t("Data calls per chat turn", "Datacalls per chatbeurt"), 1, 60, enforced=False,
            detail=_t("Server-wide today (FRONTIER_HARNESS_CALLS_PER_TURN)", "Nu nog server-breed (FRONTIER_HARNESS_CALLS_PER_TURN)")),
    # --- forecast
    Setting("forecast.official_only", "forecast", "bool", True, _t("Official runs only", "Alleen officiële runs")),
    Setting("forecast.show_passport", "forecast", "bool", True, _t("Show the model passport", "Modelpaspoort tonen")),
    # --- scenario
    Setting("scenario.max_driver_change_pct", "scenario", "int", 50, _t("Max driver change (%)", "Max. driverwijziging (%)"), 1, 500),
    Setting("scenario.monte_carlo_max_runs", "scenario", "int", 1000, _t("Max Monte Carlo runs", "Max. Monte Carlo-runs"), 0, 20000),
    Setting("scenario.save_drafts", "scenario", "bool", False, _t("Agent may save draft scenarios", "Agent mag conceptscenario's opslaan"),
            enforced=False, detail=_t("Not yet active: saving needs the simulation module's permission checks first",
                                      "Nog niet actief: opslaan vraagt eerst de rechtencontrole van de simulatiemodule")),
    # --- documents (search)
    Setting("documents.admin_only_visible", "documents", "bool", False, _t("Admin-only documents usable for admins", "Admin-documenten bruikbaar voor admins")),
    # --- web
    Setting("web.enabled", "web", "bool", True, _t("Web search for the organisation", "Websearch voor de organisatie")),
    Setting("web.max_searches", "web", "int", 3, _t("Max web searches per run", "Max. webzoekopdrachten per run"), 0, 10),
    Setting("web.blocked_sites", "web", "list", [], _t("Blocked sites", "Geblokkeerde sites")),
    # --- memory
    Setting("memory.use", "memory", "bool", True, _t("Use memories", "Herinneringen gebruiken")),
    Setting("memory.learn", "memory", "choice", "suggest", _t("Learn mode", "Leermodus"), choices=("off", "suggest")),
    # --- documents out
    Setting("docs_out.enabled", "documents_out", "bool", True, _t("Agent may draft documents", "Agent mag documenten opstellen")),
    Setting("docs_out.formats", "documents_out", "list", ["docx", "pdf", "xlsx", "pptx"], _t("Formats", "Formaten")),
    Setting("docs_out.draft_watermark", "documents_out", "bool", True, _t("Watermark drafts", "Watermerk op concepten")),
    # --- work
    Setting("tasks.enabled", "work", "bool", True, _t("Agent may draft tasks", "Agent mag taken opstellen")),
    Setting("tasks.assign_others", "work", "bool", True, _t("Draft tasks for others", "Taken voor anderen opstellen")),
    Setting("tasks.max_per_run", "work", "int", 5, _t("Max draft tasks per run", "Max. concepttaken per run"), 0, 20),
    Setting("projects.enabled", "work", "bool", False, _t("Agent may draft projects", "Agent mag projecten opstellen"),
            enforced=False, detail=_t("Not yet active: a project needs the project wizard's checks first",
                                      "Nog niet actief: een project vraagt eerst de controles van de projectwizard")),
    # --- dashboards
    Setting("dashboards.enabled", "dashboards", "bool", True, _t("Agent may draft dashboards", "Agent mag dashboards opstellen")),
    Setting("dashboards.private_until_published", "dashboards", "bool", True, _t("Draft dashboards stay private", "Conceptdashboards blijven privé")),
    # --- plugins (Admin → Agents → Plugins): the outside systems an administrator asked to connect (sidekick.plugins)
    Setting("plugins.requested", "plugins", "list", [], _t("Plugins requested", "Aangevraagde plugins"), enforced=False,
            detail=_t("A request: the connector is built and connected by the platform team",
                      "Een aanvraag: de koppeling wordt door het platformteam gebouwd en gekoppeld")),
    # --- governance
    Setting("verify.always_label", "governance", "bool", True, _t("Always show the check label", "Controlelabel altijd tonen")),
    Setting("verify.allow_unverified", "governance", "bool", True, _t("Allow answers with unverified figures", "Antwoorden met ongecontroleerde cijfers toestaan")),
)

def _team_settings() -> tuple[Setting, ...]:
    """Per team agent: on or off, and what an administrator may edit (owner, 19 Nov 2026: "more edit rights"): its
    skills (at most five, from the library), its tools (a subset of its own: narrowed, never extended) and the
    organisation's own instructions added to its brief. An empty list or text keeps the agent's defaults."""
    from auto_ontology.harness.sidekick.team import TEAM  # noqa: PLC0415

    out: list[Setting] = []
    for m in TEAM:
        out += [
            Setting(f"team.{m.id}", "team", "bool", True, _t(f"{m.name} on", f"{m.name} aan")),
            Setting(f"team.{m.id}.skills", "team", "list", [], _t(f"{m.name}: skills (max. 5)", f"{m.name}: skills (max. 5)"),
                    hi=MAX_SKILLS),
            Setting(f"team.{m.id}.tools", "team", "list", [], _t(f"{m.name}: tools (a subset of its own)",
                                                                 f"{m.name}: tools (een deel van de eigen tools)")),
            Setting(f"team.{m.id}.instructions", "team", "text", "", _t(f"{m.name}: organisation instructions",
                                                                       f"{m.name}: instructies van de organisatie"),
                    hi=MAX_INSTRUCTIONS),
        ]
    return tuple(out)


def _agent_settings() -> tuple[Setting, ...]:
    """Per agent, the Chief of Staff included: how it runs (owner, 19 Nov 2026: "cost limits, the LLM model, where it is
    hosted, plugins"; ``runtime.py``). "default" keeps the gateway's model and the organisation's effort."""
    from auto_ontology.harness.sidekick import runtime  # noqa: PLC0415

    out: list[Setting] = [
        Setting("hosting.requested", "hosting", "list", [], _t("Model hosting requested", "Aangevraagde modelhosting"),
                enforced=False, detail=_t("A request: the platform team configures the host",
                                          "Een aanvraag: het platformteam richt de host in")),
    ]
    for aid in runtime.agent_ids():
        out += [
            Setting(f"agent.{aid}.model", "agent_runtime", "choice", "default", _t(f"{aid}: model", f"{aid}: model"),
                    choices=tuple(m for m, _ in runtime.MODELS)),
            Setting(f"agent.{aid}.effort", "agent_runtime", "choice", "default", _t(f"{aid}: effort", f"{aid}: inspanning"),
                    choices=runtime.EFFORTS),
            Setting(f"agent.{aid}.hosting", "agent_runtime", "choice", "platform_gateway",
                    _t(f"{aid}: hosting", f"{aid}: hosting"), choices=tuple(h.id for h in runtime.HOSTS)),
            Setting(f"agent.{aid}.daily_cost_usd", "agent_runtime", "int", 0,
                    _t(f"{aid}: daily cost limit (USD, 0 = none of its own)", f"{aid}: daglimiet kosten (USD, 0 = geen eigen)"),
                    0, runtime.MAX_DAILY_COST_USD),
            Setting(f"agent.{aid}.plugins_off", "agent_runtime", "list", [],
                    _t(f"{aid}: plugins switched off", f"{aid}: uitgeschakelde plugins")),
            # the data it may read (owner, 20 Nov 2026): SQL sources and ontology objects; empty: every catalogued table
            Setting(f"agent.{aid}.data_objects", "agent_runtime", "list", [],
                    _t(f"{aid}: data objects it may read", f"{aid}: data-objecten die het mag lezen")),
        ]
    return tuple(out)


MAX_SKILLS = 5
MAX_INSTRUCTIONS = 2000
CATALOGUE = CATALOGUE + _team_settings() + _agent_settings()
BY_KEY = {s.key: s for s in CATALOGUE}

DDL = """
CREATE TABLE IF NOT EXISTS sidekick_setting (
    tenant_id text NOT NULL,
    key text NOT NULL,
    value jsonb NOT NULL,
    by_user text NOT NULL,
    at timestamptz NOT NULL DEFAULT now(),
    reason text NOT NULL,
    PRIMARY KEY (tenant_id, key)
);
"""
_ready = False
_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_TTL = 30.0


class SettingError(ValueError):
    pass


def _conn() -> Any:
    from auto_ontology.server.packs.admin import _conn as admin_conn  # noqa: PLC0415

    global _ready
    c = admin_conn()
    if not _ready:
        c.execute(DDL)
        _ready = True
    return c


def validate(key: str, value: Any) -> Any:
    s = BY_KEY.get(key)
    if s is None:
        raise SettingError(f"unknown setting {key}")
    if s.kind == "bool":
        if not isinstance(value, bool):
            raise SettingError(f"{key} is on or off")
        return value
    if s.kind == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise SettingError(f"{key} is a whole number")
        if (s.lo is not None and value < s.lo) or (s.hi is not None and value > s.hi):
            raise SettingError(f"{key} is between {s.lo} and {s.hi}")
        return value
    if s.kind == "choice":
        if value not in s.choices:
            raise SettingError(f"{key} is one of {', '.join(s.choices)}")
        if key.startswith("agent.") and key.endswith(".hosting"):
            from auto_ontology.harness.sidekick import runtime  # noqa: PLC0415

            if not runtime.host_connected(runtime.HOSTS_BY_ID[value]):
                raise SettingError(f"{key}: {runtime.HOSTS_BY_ID[value].name} is not configured on this platform; "
                                   "request it instead")
        return value
    if s.kind == "text":
        if not isinstance(value, str) or len(value) > (s.hi or 2000):
            raise SettingError(f"{key} is a text of at most {s.hi or 2000} characters")
        return value.strip()
    if key.startswith("team.") and key.count(".") == 2:
        return _team_list(key, value)
    if key.startswith("agent.") and key.endswith(".data_objects"):
        from auto_ontology.server import agent_data  # noqa: PLC0415

        if not isinstance(value, list) or not all(
                isinstance(v, str) and v.split(":", 1)[0] in ("table", "term") and len(v) < 300 for v in value):
            raise SettingError(f"{key} is a list of table:<schema>.<table> and term:<id>")
        if len(value) > agent_data.MAX_OBJECTS:
            raise SettingError(f"{key}: at most {agent_data.MAX_OBJECTS} objects")
        return list(dict.fromkeys(value))
    if key.startswith("agent.") and key.endswith(".plugins_off"):
        from auto_ontology.harness.sidekick.runtime import PLUGIN_TOOLS  # noqa: PLC0415

        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise SettingError(f"{key} is a list of plugins")
        unknown = [v for v in value if v not in PLUGIN_TOOLS]
        if unknown:
            raise SettingError(f"{key}: {', '.join(unknown)} is not a connected plugin an agent uses")
        return list(dict.fromkeys(value))
    if key == "hosting.requested":
        from auto_ontology.harness.sidekick.runtime import HOSTS_BY_ID  # noqa: PLC0415

        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise SettingError(f"{key} is a list of hosts")
        unknown = [v for v in value if v not in HOSTS_BY_ID]
        if unknown:
            raise SettingError(f"{key}: {', '.join(unknown)} is not a host of the catalogue")
        return list(dict.fromkeys(value))
    if key == "plugins.requested":
        from auto_ontology.harness.sidekick.plugins import BY_ID as PLUGINS  # noqa: PLC0415

        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise SettingError(f"{key} is a list of plugins")
        unknown = [v for v in value if v not in PLUGINS]
        if unknown:
            raise SettingError(f"{key}: {', '.join(unknown)} is not a plugin of the catalogue")
        return list(dict.fromkeys(value))
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value) or len(value) > 50:
        raise SettingError(f"{key} is a list of at most 50 texts")
    return [v.strip()[:200] for v in value if v.strip()]


def _team_list(key: str, value: Any) -> list[str]:
    """A team agent's skills (at most five, each one the library knows) or tools (only its own: never extended)."""
    from auto_ontology.harness.sidekick.team import BY_ID, skill_names  # noqa: PLC0415

    _, mid, what = key.split(".")
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise SettingError(f"{key} is a list of names")
    items = list(dict.fromkeys(v.strip() for v in value if v.strip()))
    if what == "tools":
        own = set(BY_ID[mid].tools)
        extra = [t for t in items if t not in own]
        if extra:
            raise SettingError(f"{key}: {', '.join(extra)} is not one of the agent's own tools; tools are only narrowed")
        return items
    if len(items) > MAX_SKILLS:
        raise SettingError(f"{key}: at most {MAX_SKILLS} skills")
    unknown = [n for n in items if n not in skill_names()]
    if unknown:
        raise SettingError(f"{key}: {', '.join(unknown)} is not a skill of the library")
    return items


def values(tenant_id: str) -> dict[str, Any]:
    """Every setting of the organisation: its stored value, else the default. Cached briefly."""
    hit = _cache.get(tenant_id)
    if hit and time.time() - hit[0] < _TTL:
        return dict(hit[1])
    out = {s.key: s.default for s in CATALOGUE}
    with _conn() as c:
        for r in c.execute("SELECT key, value FROM sidekick_setting WHERE tenant_id=%s", (tenant_id,)).fetchall():
            if r["key"] in BY_KEY:
                out[r["key"]] = r["value"]
    _cache[tenant_id] = (time.time(), out)
    return dict(out)


def get(tenant_id: str, key: str) -> Any:
    return values(tenant_id)[key]


def change(tenant_id: str, actor: str, changes: dict[str, Any], reason: str) -> dict[str, Any]:
    """Store *changes* (validated, all or nothing), audited with *reason*."""
    from auto_ontology.server.packs.admin import _audit  # noqa: PLC0415

    checked = {k: validate(k, v) for k, v in changes.items()}
    before = values(tenant_id)
    with _conn() as c, c.transaction():
        for k, v in checked.items():
            c.execute(
                "INSERT INTO sidekick_setting (tenant_id, key, value, by_user, reason) VALUES (%s,%s,%s::jsonb,%s,%s) "
                "ON CONFLICT (tenant_id, key) DO UPDATE SET value=EXCLUDED.value, by_user=EXCLUDED.by_user, "
                "at=now(), reason=EXCLUDED.reason",
                (tenant_id, k, json.dumps(v), actor, reason),
            )
        _audit(c, tenant_id, actor, "sidekick_settings_changed", "sidekick", checked, reason)
    _cache.pop(tenant_id, None)
    _version(tenant_id, actor, reason, before, checked)
    return values(tenant_id)


def _subject(key: str) -> str | None:
    """The agent a setting belongs to, as a version subject (``agent:<id>``); None for organisation-wide ones."""
    parts = key.split(".")
    if parts[0] in ("team", "agent") and len(parts) >= 3:
        return f"agent:{parts[1]}"
    if parts[0] == "team" and len(parts) == 2:
        return f"agent:{parts[1]}"
    if parts[0] == "sidekick":
        return "agent:chief_of_staff"
    return None


def _version(tenant_id: str, actor: str, reason: str, before: dict[str, Any], after: dict[str, Any]) -> None:
    """One version per agent the save touched (server/versions.py: "a git version" per agent, owner 20 Nov 2026)."""
    from auto_ontology.server import versions  # noqa: PLC0415

    by: dict[str, dict[str, dict[str, Any]]] = {}
    for k, v in after.items():
        subject = _subject(k)
        if subject:
            by.setdefault(subject, {})[k] = {"before": before.get(k), "after": v}
    for subject, changes in by.items():
        versions.record(tenant_id, subject, changes, actor, reason)


def view(tenant_id: str, lang: str = "en") -> list[dict[str, Any]]:
    """The settings as Admin shows them."""
    current = values(tenant_id)
    return [
        {
            "key": s.key,
            "group": s.group,
            "kind": s.kind,
            "title": s.title.get(lang, s.title["en"]),
            "detail": s.detail.get(lang, s.detail.get("en", "")),
            "value": current[s.key],
            "default": s.default,
            "min": s.lo,
            "max": s.hi,
            "choices": list(s.choices),
            "enforced": s.enforced,
        }
        for s in CATALOGUE
    ]
