"""The agent registry: every model call the platform makes is made by a named, registered agent.

There are no anonymous model calls. Each background LLM function -- tile analysis, refresh, suggestions, decks, work
preparation, gate review, the ontology suggesters, PII detection, chat -- is an *agent* with an id, a name, what it
does, what it may do (``read`` or ``propose``; no agent approves, publishes or changes a figure) and the code it runs
in. The registry has two parts:

* the platform agents below, which every organisation has (feature parity across organisations);
* the module agents (``modules/<module>/agents/*.yaml``), which an organisation has when it uses that module.

Every run is recorded in ``ai_agent_run`` by the AI gate (``ai_budget``): the organisation, the agent, who it acted
for, what it acted on (a work item, a tile, a dashboard...), the model, tokens and outcome. The agent of a run is the
one named by the enclosing ``ai_budget.for_tenant(..., agent=...)`` block, else the module agent the provider was
given, else the platform agent whose code made the call (read from the call stack). A run no agent claims is recorded
as ``unregistered`` and shows up in Admin -> Agents as a defect to fix.

Admin -> Agents lists an organisation's agents with their runs; the runs are also shown to every member of the
organisation in the audit trails of what the agents acted on (``/api/agents/runs``, the work item audit trail).
"""

from __future__ import annotations

import contextlib
import contextvars
import logging
import sys
import threading
from dataclasses import asdict, dataclass
from typing import Any, Iterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

logger = logging.getLogger(__name__)

UNREGISTERED = "unregistered"


@dataclass(frozen=True)
class AgentDef:
    id: str
    name: str
    purpose: str
    feature: str  # the AI budget bucket it is counted in (ai_budget.FEATURES)
    authority: str = "read"  # read | propose — never more
    paths: tuple[str, ...] = ()  # module prefixes whose model calls are this agent's
    scope: str = "platform"  # platform, or the module id
    model: str | None = None
    provider: str | None = None
    tools: tuple[dict[str, Any], ...] = ()
    runs_in: str | None = None  # where the platform calls it; None: registered, not called by the platform yet
    status: str = "active"  # active | deprecated (a deprecated agent is listed, never called)
    # where the Agent Store lists it (owner, 20 Nov 2026): a catalogue module and the feature's feature code
    store_module: str | None = None
    store_feature: str | None = None
    # the person who carries it (owner, 20 Nov 2026: one registry, one unique name and portrait per agent): a figure
    # of the frontend's AGENT_FIGURES, declared in the agent's yaml (``figure:``); None for a deprecated agent
    figure: str | None = None
    # the team agent (harness/sidekick/team.py) this module agent is the runtime of (``serves:`` in its yaml): its
    # runs count as that agent's and it is not listed as an agent of its own (the scenario chat is Youssef's)
    serves: str | None = None
    # a coming-soon agent (coming_soon()): what in it is derived rather than taken from the reference, its source, and
    # the person's name it carries
    derived: bool = False
    source: str | None = None
    person: str | None = None

    @property
    def kind(self) -> str:
        """``default``: every organisation has it; ``module``: an organisation has it when it uses the module."""
        return "default" if self.scope == "platform" else "module"

    def public(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("paths")
        d["tools"] = list(self.tools)
        d["kind"] = self.kind
        d["implemented"] = self.runs_in is not None
        return d


PLATFORM: tuple[AgentDef, ...] = (
    AgentDef("chat_assistant", "Chat assistant", "Answers a person's questions in chat from the organisation's data, "
             "with every figure cited.", "chat", "read",
             ("auto_ontology.server.chat", "auto_ontology.retrieval.interactive")),
    AgentDef("sql_analyst", "Data question analyst", "Turns a question into checked SQL over the warehouse, validates "
             "it and reads the result (chat only).", "chat", "read",
             ("auto_ontology.retrieval.text_to_sql", "auto_ontology.retrieval.entity_coverage")),
    AgentDef("evidence_assistant", "Evidence assistant", "Answers questions about a work item's evidence in its "
             "context panel.", "chat", "read", ("auto_ontology.server.work.context",)),
    AgentDef("tile_analyst", "Tile analyst", "Writes the analysis behind a dashboard tile (the ✦ Analyse pop-up), "
             "grounded in the tile's rows.", "tile_analysis", "read",
             ("auto_ontology.server.packs.insights", "auto_ontology.server.ecl_dashboard.insights")),
    AgentDef("dashboard_refresh", "Dashboard refresh agent", "Re-runs the tile analyses of a dashboard when its data "
             "changes.", "refresh", "read", ("auto_ontology.server.packs.refresh",)),
    AgentDef("suggestion_agent", "Suggestion agent", "Proposes the questions and next steps shown on Home and the "
             "dashboards.", "suggestions", "propose", ("auto_ontology.server.packs.suggest",
                                                       "auto_ontology.server.packs.home")),
    AgentDef("report_writer", "Report writer", "Drafts decks and reports from dashboards for a named reviewer.",
             "deck", "propose", ("auto_ontology.server.packs.reports", "auto_ontology.server.ecl_dashboard.report",
                                 "auto_ontology.server.ecl_dashboard.synth")),
    AgentDef("dashboard_builder", "Dashboard builder", "Proposes custom analyses, canvases and generated views a "
             "person asked for.", "other", "propose",
             ("auto_ontology.server.packs.custom", "auto_ontology.server.ecl_dashboard.canvas",
              "auto_ontology.server.ecl_dashboard.openui", "auto_ontology.server.ecl_dashboard.oiu",
              "auto_ontology.server.ecl_dashboard.personal")),
    AgentDef("automation_agent", "Automation agent", "Runs the scheduled agent tasks (automations) a person set up.",
             "other", "propose", ("auto_ontology.server.ecl_dashboard.agent_tasks",
                                  "auto_ontology.server.ecl_dashboard.automation")),
    AgentDef("translator", "Translator", "Translates the interface and answers into the reader's language.", "other",
             "read", ("auto_ontology.server.ecl_dashboard.i18n",)),
    AgentDef("brand_agent", "Brand agent", "Proposes the organisation's colours from its logo.", "other", "propose",
             ("auto_ontology.server.packs.brand",)),
    AgentDef("ontology_builder", "Ontology builder", "Proposes the semantic layer: terms, keys, relations and column "
             "descriptions, for a data steward to confirm.", "other", "propose",
             ("auto_ontology.semantic", "auto_ontology.server.sql_attributes")),
    AgentDef("pii_detector", "PII detector", "Flags columns that may hold personal data.", "other", "propose",
             ("auto_ontology.pii_detection",)),
    AgentDef("predictive_discovery", "Predictive discovery agent", "Proposes prediction targets and queries for "
             "Predictive Intelligence.", "other", "propose",
             ("auto_ontology.server.predict", "auto_ontology.retrieval.kumo")),
    AgentDef("answer_judge", "Answer judge", "Grades how the Chief of Staff compiled its team's answers (LLM as a "
             "judge, a different model from the writer): a fixed rubric, and how each agent's answer was used.",
             "chat", "read", ("auto_ontology.server.chat.answer_judge",)),
    AgentDef("skill_evaluator", "Skill evaluator", "Scores the agents' answers against the eval rubrics.", "other",
             "read", ("auto_ontology.server.ecl_dashboard.skill_evals", "modules._platform.evals")),
    AgentDef("work_preparer", "Work preparer", "Prepares a work item for its owner: summary, facts, unknowns and the "
             "routes with their evidence (used where the module has no work preparer of its own).", "work", "propose",
             ("auto_ontology.server.work.prework",)),
    AgentDef("gate_reviewer", "Gate reviewer", "Reviews a gate's evidence before the human decision and lists what "
             "is missing.", "work", "propose", ("auto_ontology.server.work.gate_review",)),
    AgentDef("morning_brief", "Morning brief agent", "Writes each person's morning brief on the AI Cockpit: what "
             "changed, what waits for their decision and the risks, every figure cited from governed rows; its prompt "
             "is versioned per person with an organisation default.", "work", "read",
             ("auto_ontology.server.work.morning_brief",)),
)
PLATFORM = tuple(AgentDef(**{**asdict(a), "paths": a.paths, "tools": a.tools,
                              "runs_in": a.runs_in or ", ".join(a.paths)}) for a in PLATFORM)
BY_ID = {a.id: a for a in PLATFORM}

# Where each module agent runs (a module agent is called when the work belongs to its module):
# the agent's name -> the platform function that calls it.
MODULE_ROLES: dict[str, str] = {
    "tile_analyst": "the ✦ Analyse pop-up of the module's dashboard tiles (packs/insights.py)",
    "finance_review": "the ✦ Analyse pop-up of the module's dashboard tiles (packs/insights.py)",
    "report_writer": "decks of the module's dashboards (packs/reports.py)",
    "page_writer": "writing on a canvas page (ecl_dashboard/canvas.py)",
    "work_preparer": "preparing the module's work items (work/prework.py)",
    "workflow_review": "the gate reviews of the module's processes (work/gate_review.py)",
    "peer_analyst": "comparability notes on a peer basket for the reviewer (fpa/peers.py)",
    "scenario_agent": "the chat beside Scenario Planning (fpa/cockpit/router.py)",
}
# the module agent a platform function uses, in order of preference
FOR_FUNCTION: dict[str, tuple[str, ...]] = {
    "tile_analysis": ("tile_analyst", "finance_review"),
    "deck": ("report_writer",),
    "canvas": ("page_writer",),
}


def module_agent_id(module_id: str | None, function: str) -> str | None:
    """The module's agent for a platform function (``tile_analysis``, ``deck``, ``canvas``), if it has one."""
    if not module_id:
        return None
    ids = {a.id for a in module_agents((module_id,)) if a.status == "active"}
    return next((f"{module_id}.{n}" for n in FOR_FUNCTION.get(function, ()) if f"{module_id}.{n}" in ids), None)


def module_agents(module_ids: tuple[str, ...] | list[str] | None = None, *,
                  include_deprecated: bool = False) -> list[AgentDef]:
    """The agents of the modules (all modules when *module_ids* is None). Deprecated agents are removed from every
    list (owner, 20 Nov 2026: "remove all deprecated agents"); ``include_deprecated`` keeps them for resolving the
    name of a past run in the audit trail, which is never deleted."""
    try:
        from modules._platform import registry  # noqa: PLC0415

        mods = registry.modules()
    except Exception:  # noqa: BLE001
        logger.warning("agents: the module registry could not be read", exc_info=True)
        return []
    out: list[AgentDef] = []
    for mid, m in sorted(mods.items()):
        if module_ids is not None and mid not in module_ids:
            continue
        for name, a in m.agents().items():
            authority = "propose" if any(t.get("authority") == "propose" for t in a.get("tools") or []) else "read"
            place = STORE_PLACE.get(f"{mid}.{name}", (m.manifest.get("store_module") or mid, None))
            out.append(AgentDef(f"{mid}.{name}", f"{m.title} — {name.replace('_', ' ')}",
                                str(a.get("role") or name.replace("_", " ")).strip(),
                                "work" if name in ("work_preparer", "workflow_review", "finance_review") else
                                "tile_analysis" if name == "tile_analyst" else "other",
                                authority, (), mid, a.get("model"), a.get("provider"), tuple(a.get("tools") or ()),
                                MODULE_ROLES.get(name),
                                "deprecated" if m.manifest.get("status") == "deprecated" else _status(mid, name),
                                place[0], place[1], a.get("figure"), a.get("serves")))
    return out if include_deprecated else [a for a in out if a.status != "deprecated"]


# The Agent Store's place of the module agents (owner, 20 Nov 2026): one agent per feature, so these work across
# Budgeting & FP&A (the feature agents are the Chief of Staff's specialists, harness/sidekick/team.py). A module folder
# may name the catalogue module it belongs to (``store_module`` in module.yaml, e.g. the FP&A cockpit). Only agents
# that exist are listed: no planned agents (owner, 20 Nov 2026: "remove every agent that does not exist").
STORE_PLACE: dict[str, tuple[str, str | None]] = {
    "budgeting_fpa.work_preparer": ("budgeting_fpa", None),
    "budgeting_fpa.workflow_review": ("budgeting_fpa", None),
    "budgeting_fpa.scenario_agent": ("budgeting_fpa", None),
}


def store_modules() -> list[dict[str, Any]]:
    """The Agent Store's modules in catalogue order, each with its features (feature code and name). The deprecated
    module folders are no longer listed: their agents were removed (owner, 20 Nov 2026)."""
    out: list[dict[str, Any]] = []
    try:
        from modules._platform import catalogue as product  # noqa: PLC0415

        out = [{"id": m["id"], "name": m["name"], "status": "active",
                "features": [{"code": f["code"], "name": f["name"]} for f in m["features"]]}
               for m in product.catalogue()["modules"]]
    except Exception:  # noqa: BLE001
        logger.warning("agents: the product catalogue could not be read", exc_info=True)
    return out


def _status(module_id: str, name: str) -> str:
    """The legacy FP&A presentation's own agents are deprecated while that experience is off (fpa/legacy.py)."""
    from auto_ontology.server.fpa import legacy  # noqa: PLC0415

    return "deprecated" if module_id == legacy.MODULE and name in legacy.LEGACY_AGENTS and not legacy.ui_enabled() \
        else "active"


COMING_SOON = "coming_soon"
_coming: list[AgentDef] | None = None


def coming_soon() -> list[AgentDef]:
    """The agents that do not exist yet (modules/_platform/coming_soon_agents.yaml; owner, 20 Nov 2026): one per
    catalogue feature without an agent and the reference's functional agents, each with a name, role, purpose and
    portrait. Listed with status ``coming_soon``; never called — the AI gate refuses them (ai_governance.hub)."""
    global _coming
    if _coming is not None:
        return _coming
    try:
        from pathlib import Path  # noqa: PLC0415

        import yaml  # noqa: PLC0415

        path = Path(__file__).resolve().parents[2] / "modules" / "_platform" / "coming_soon_agents.yaml"
        rows = (yaml.safe_load(path.read_text()) or {}).get("agents") or []
    except Exception:  # noqa: BLE001
        logger.warning("agents: the coming-soon list could not be read", exc_info=True)
        rows = []
    out = []
    for r in rows:
        module = str(r.get("module") or "functional")
        out.append(AgentDef(
            str(r["id"]), f"{r['name']} — {r['role']}", str(r.get("purpose") or ""), "other",
            "propose" if r.get("authority") == "propose" else "read", (), "platform" if module == "functional" else module,
            None, None, (), None, COMING_SOON, None if module == "functional" else module,
            str(r["feature"]) if r.get("feature") else None, str(r.get("portrait") or "") or None, None,
            derived=bool(r.get("derived")), source=str(r.get("source") or "") or None, person=str(r["name"])))
    _coming = out
    return out


def for_tenant(tenant: Any) -> list[AgentDef]:
    """The agents of one organisation: every platform agent, and the agents of the modules it uses."""
    return [*PLATFORM, *module_agents(tuple(getattr(tenant, "modules", ()) or ()))]


# Agents that moved to another module keep their history under the new id (scripts/migrate_fpa_cockpit.py renames the
# stored rows; an old id that still turns up resolves here)
RENAMED: dict[str, str] = {"fpa_cockpit.scenario_agent": "budgeting_fpa.scenario_agent"}


def get(agent_id: str) -> AgentDef | None:
    agent_id = RENAMED.get(agent_id, agent_id)
    if agent_id in BY_ID:
        return BY_ID[agent_id]
    return next((a for a in [*module_agents(include_deprecated=True), *coming_soon()] if a.id == agent_id), None)


def name_of(agent_id: str | None) -> str:
    if not agent_id or agent_id == UNREGISTERED:
        return "Unregistered agent"
    a = get(agent_id)
    return a.name if a else agent_id.replace("_", " ").replace(".", " — ")


# ----------------------------------------------------------------------------------------------- logical agents

# Step 03 (Agent Registry, Prompt & Skills Library): the *logical* agents of Frontier Finance. A logical agent is an
# accountable specialisation -- role, prompt bundle, declared capabilities, origins it may be invoked from, output
# schema -- not a separate process or model. The runtime agents above stay what records a model call; a logical agent
# names which runtime agent (alias) carries it out. Status: ``active`` (may run), ``draft`` (registered profile, never
# invoked), ``deprecated``. Every authority is read or propose; approval, publication, overrides and figure changes stay
# with people and the Work runtime (S03-A3-04). Docs: docs/agents/AGENT_REGISTRY_CONTRACT.md.

#: authorities a logical agent may hold -- never more (AR-05)
LOGICAL_AUTHORITIES = ("read", "propose")
#: names that would make a tool an approval, publication or write: refused when an agent declares one (AR-05)
FORBIDDEN_TOOL_WORDS = ("approve", "approval", "publish", "override", "freeze", "sign_off", "signoff", "book",
                        "post_journal", "write", "delete", "transfer", "grant", "certify", "release")
#: the invocation origins of Step 03 §6.2 (the harness origins map onto them in ai_governance.policy)
ORIGINS = ("user_chat_data_turn", "user_chat_turn", "explicit_owner_request", "work_auto_prepare", "post_gate_review",
           "widget_action", "scheduled_refresh", "background", "data_steward_task", "completed_project_request")


@dataclass(frozen=True)
class LogicalAgent:
    id: str
    name: str
    business_role: str
    purpose: str
    status: str  # active | draft | deprecated
    phase: str  # P0 | P1 | P2 (spec §3.1)
    aliases: tuple[str, ...]
    module_owner: str  # "platform" or the module id
    runtime_adapter: str | None  # the platform code that invokes it today; None = no runtime yet
    allowed_origins: tuple[str, ...]
    authority: tuple[str, ...]
    output_schema: str
    prompt_layers: tuple[tuple[int, str], ...]  # (layer, prompt key); "{module}" = the module of the work
    capabilities: tuple[str, ...]  # declared handler ids (ai_governance.policy decides what may run)
    model_profile: str = "finance_structured_standard"
    decision_critical: bool = False  # four-eyes on its prompts; a pinned run never falls back (S03-A3-07, -15)
    candidate_prompts: tuple[str, ...] = ()  # shipped v1 prompt files not (yet) in the runtime bundle
    triggers: str = ""
    version: str = "1.0.0"
    execution_policy: tuple[tuple[str, Any], ...] = (("timeout_seconds", 120), ("max_input_evidence_items", 40),
                                                     ("max_output_tokens", 3000), ("retry", "bounded"))

    def public(self) -> dict[str, Any]:
        d = asdict(self)
        d["prompt_layers"] = [{"layer": n, "key": k} for n, k in self.prompt_layers]
        d["execution_policy"] = dict(self.execution_policy)
        for k in ("aliases", "allowed_origins", "authority", "capabilities", "candidate_prompts"):
            d[k] = list(d[k])
        return d


GOV = (1, "platform/ff_core_governance")
CATALOG: tuple[LogicalAgent, ...] = (
    LogicalAgent("ff.sidekick.coordinator", "Chief of Staff", "Every member (chat)",
                 "Understands the person's intent, routes to the least-privileged capabilities and aggregates verified "
                 "outputs.", "draft", "P0", ("chat_assistant",), "platform", "harness.router (chat turn) — adapter only",
                 ("user_chat_data_turn", "user_chat_turn"), ("read", "propose"), "ff.sidekick.CoordinatorResult.v1",
                 (GOV, (2, "platform/ff_sidekick_coordinator")),
                 ("data.sql_read", "ontology.search", "knowledge.search", "knowledge.fetch_evidence", "finance.verify"),
                 triggers="A person's chat message"),
    LogicalAgent("ff.fpa.financial_analyst", "Financial analyst", "FP&A Analyst",
                 "Explains actuals, the baseline and financial movements from governed metric and engine results; "
                 "NEEDS_DATA when a source is missing.", "active", "P0",
                 ("budgeting_fpa.finance_review", "budgeting_fpa/finance_review", "finance_review"), "budgeting_fpa",
                 None, ("explicit_owner_request", "widget_action", "work_auto_prepare"), ("read", "propose"),
                 "ff.fpa.BaselineFinding.v1",
                 (GOV, (2, "budgeting_fpa/ff_financial_analyst"), (3, "budgeting_fpa/ff_forecast_explainer")),
                 ("dashboards.tile_rows", "work.forecast_facts", "knowledge.search", "agent.output_proposal"),
                 triggers="Widget inspect, Work pre-work (runtime arrives with the Step 05 baseline APIs)"),
    LogicalAgent("ff.fpa.diagnostics", "Digital diagnostics", "FP&A Analyst, Financial Controller",
                 "Separates computed variance contributions from hypotheses; names the unexplained residual.", "draft",
                 "P0", (), "budgeting_fpa", None, ("explicit_owner_request", "widget_action"), ("read", "propose"),
                 "ff.fpa.DiagnosticsResult.v1", (GOV, (2, "budgeting_fpa/ff_diagnostics")),
                 ("dashboards.tile_rows", "fpa.variance_bridge", "agent.output_proposal"),
                 triggers="An analyst's request on a material variance"),
    LogicalAgent("ff.fpa.target_advisor", "Target advisor", "FP&A Analyst, Budget Owner",
                 "Proposes target directions with driver assumptions; every amount comes from a deterministic engine "
                 "run it requested.", "draft", "P0", (), "budgeting_fpa", None, ("explicit_owner_request",),
                 ("read", "propose"), "ff.fpa.TargetAdvice.v1", (GOV, (2, "budgeting_fpa/ff_target_advisor")),
                 ("fpa.scenario_preview", "work.forecast_facts", "agent.output_proposal"),
                 triggers="A draft target workflow (after the Step 06 finance API)"),
    LogicalAgent("ff.fpa.scenario_challenger", "Scenario challenger", "FP&A Head, FP&A Analyst",
                 "Challenges target alternatives with version-pinned scenario, sensitivity and constraint results; "
                 "abstains when the evidence cannot discriminate.", "draft", "P1", (), "budgeting_fpa", None,
                 ("explicit_owner_request",), ("read", "propose"), "ff.fpa.ScenarioChallenge.v1",
                 (GOV, (2, "budgeting_fpa/ff_scenario_challenger")),
                 ("fpa.scenario_preview", "fpa.sensitivity", "agent.output_proposal"),
                 triggers="Before a target submission, or on demand"),
    LogicalAgent("ff.fpa.optimization_advisor", "Optimization advisor", "FP&A Head, FP&A Analyst",
                 "Explains verified optimization options, their trade-offs and missing evidence from the deterministic "
                 "Optimization Engine; never solves, invents a bound or approves (spec 02 §10).", "draft", "P1", (),
                 "budgeting_fpa", None, ("explicit_owner_request", "widget_action"), ("read", "propose"),
                 "ff.fpa.OptimizationAdvice.v1", (GOV, (2, "budgeting_fpa/ff_optimization_advisor")),
                 ("optimization.catalog_read", "optimization.problem_validate", "optimization.candidate_read",
                  "agent.output_proposal"),
                 decision_critical=True,
                 candidate_prompts=("budgeting_fpa/ff_optimization_challenge",
                                    "budgeting_fpa/ff_optimization_decision_brief"),
                 triggers="A person's request on an optimization run (the pack is deterministic until P1)"),
    LogicalAgent("ff.work.decision_preparer", "Decision preparer", "The work item's human owner",
                 "Prepares a human decision dossier: facts citing evidence, one option per permitted route, unknowns. "
                 "Never changes owner, state or artifact.", "active", "P0",
                 ("work_preparer", "budgeting_fpa.work_preparer", "budgeting_fpa/work_preparer",
                  "operations.work_preparer", "credit_risk.work_preparer"), "platform", "work.prework",
                 ("work_auto_prepare", "explicit_owner_request"), ("read", "propose"),
                 "ff.work.DecisionPackage.v1 (work.prework.PackageOut)",
                 (GOV, (2, "work/prepare"), (3, "{module}/work_prepare")),
                 ("work.setup_facts", "work.step_inputs", "work.dashboard_facts", "work.forecast_facts",
                  "work.document_passages", "work.process_evidence", "work.decision_package"),
                 decision_critical=True, candidate_prompts=("platform/ff_work_prepare",),
                 triggers="A work item queued for preparation, or the owner's request"),
    LogicalAgent("ff.work.workflow_reviewer", "Workflow reviewer", "FP&A Head (advisories), the server policy",
                 "Independent post-gate findings on the exact candidate and its deterministic controls; the server "
                 "policy, never the agent, decides whether the gate passes.", "active", "P0",
                 ("gate_reviewer", "budgeting_fpa.workflow_review", "budgeting_fpa/workflow_review", "postgate_review"),
                 "platform", "work.gate_review", ("post_gate_review",), ("read", "propose"),
                 "ff.work.ReviewOut.v1 (work.gate_review.ReviewOut)",
                 (GOV, (2, "work/gate_review"), (3, "{module}/gate_final_review")),
                 ("work.gate_candidate", "work.control_results", "work.decision_record", "work.review_findings"),
                 decision_critical=True, candidate_prompts=("platform/ff_work_gate_review",),
                 triggers="Only after a human gate decision", execution_policy=(
                     ("timeout_seconds", 180), ("max_input_evidence_items", 60), ("max_output_tokens", 2500),
                     ("retry", "bounded (outbox backoff)"))),
    LogicalAgent("ff.widget.composer", "Widget composer", "FP&A Analyst (preview), Widget Publisher (publish)",
                 "Finds a reusable widget or drafts a widget definition from registered metrics; no SQL, no publish.",
                 "draft", "P1", (), "platform", None, ("explicit_owner_request",), ("read", "propose"),
                 "ff.widget.WidgetDraft.v1", (GOV, (2, "platform/ff_widget_composer")),
                 ("widget.registry_search", "metrics.registry_read", "agent.output_proposal"),
                 triggers="A person's explicit request (after the Step 02 Widget Registry)"),
    LogicalAgent("ff.data.quality_assistant", "Data quality assistant", "Data Steward",
                 "Explains one data-quality exception and proposes a controlled remediation for a reviewer.", "draft",
                 "P1", (), "platform", None, ("data_steward_task",), ("read", "propose"),
                 "ff.data.QualityFinding.v1", (GOV, (2, "platform/ff_data_quality_assistant")),
                 ("dq.exception_read", "agent.output_proposal"), triggers="An assigned Data Steward task"),
    LogicalAgent("ff.audit.narrator", "Audit narrator", "Auditor, authorised reader",
                 "Explains a completed project's decisions and versions from the append-only ledger; never rewrites it.",
                 "draft", "P2", (), "platform", None, ("completed_project_request",), ("read",),
                 "ff.audit.ProjectNarrative.v1", (GOV, (2, "platform/ff_audit_narrator")), ("work.ledger_read",),
                 triggers="On demand for a completed project"),
)
LOGICAL_BY_ID = {a.id: a for a in CATALOG}
#: legacy runtime keys with no logical owner yet: kept, resolvable, never rewritten (spec §3.1, §11)
LEGACY_HANDLERS: dict[str, str] = {
    "budgeting_fpa.peer_analyst": "fpa/peers.py comparability notes (legacy; migrates with the peer process release)",
    "budgeting_fpa/peer_analyst": "fpa/peers.py comparability notes (legacy; migrates with the peer process release)",
}


class CatalogError(ValueError):
    """A logical agent definition that may not be registered or activated."""


def validate_catalog(agents: tuple[LogicalAgent, ...] | list[LogicalAgent] = CATALOG) -> list[str]:
    """Collisions and forbidden grants in a catalog (empty = valid). AR-02 duplicate ids/aliases, AR-05 approval
    tools, an authority above propose, an unknown origin."""
    problems: list[str] = []
    seen: dict[str, str] = {}
    for a in agents:
        for name in (a.id, *a.aliases):
            if name in seen and seen[name] != a.id:
                problems.append(f"collision: {name!r} is claimed by {seen[name]} and {a.id}")
            elif name in seen:
                problems.append(f"collision: {name!r} is listed twice by {a.id}")
            seen[name] = a.id
        bad = [x for x in a.authority if x not in LOGICAL_AUTHORITIES]
        if bad:
            problems.append(f"{a.id}: authority {bad} is not read or propose")
        for cap in a.capabilities:
            low = cap.casefold().replace("-", "_").replace(".", "_")
            if any(w in low.split("_") or low.endswith(w) for w in FORBIDDEN_TOOL_WORDS):
                problems.append(f"{a.id}: capability {cap!r} would approve, publish or write")
        for o in a.allowed_origins:
            if o not in ORIGINS:
                problems.append(f"{a.id}: unknown origin {o!r}")
        if a.status not in ("active", "draft", "deprecated"):
            problems.append(f"{a.id}: unknown status {a.status!r}")
    return problems


def validate_agent_definition(a: LogicalAgent) -> None:
    """Refuse activating a definition that collides with the catalog or grants more than read/propose (AR-02, AR-05)."""
    others = [x for x in CATALOG if x.id != a.id]
    problems = validate_catalog([*others, a])
    if problems:
        raise CatalogError("; ".join(problems))


def logical_for(name: str | None) -> LogicalAgent | None:
    """The logical agent behind an id or any of its aliases (legacy runtime keys included), else None."""
    if not name:
        return None
    if name in LOGICAL_BY_ID:
        return LOGICAL_BY_ID[name]
    return next((a for a in CATALOG if name in a.aliases), None)


def resolve_name(name: str) -> dict[str, Any]:
    """Where a historic or current agent key leads: a logical agent, a legacy handler, or ``unknown``. Nothing is
    rewritten: the key stays as recorded (AR-01, S03-A3-05)."""
    a = logical_for(name)
    if a:
        return {"key": name, "kind": "logical", "agent_id": a.id, "status": a.status}
    if name in LEGACY_HANDLERS:
        return {"key": name, "kind": "legacy_handler", "agent_id": None, "handler": LEGACY_HANDLERS[name]}
    if name in BY_ID:
        return {"key": name, "kind": "platform_runtime", "agent_id": None}
    return {"key": name, "kind": "unknown", "agent_id": None}


# ----------------------------------------------------------------------------------------------- attribution

_PATHS = sorted(((p, a.id) for a in PLATFORM for p in a.paths), key=lambda x: -len(x[0]))


def infer(skip: int = 2) -> str:
    """The platform agent whose code is making the current model call (the innermost frame that matches)."""
    f = sys._getframe(skip)  # noqa: SLF001
    while f is not None:
        mod = f.f_globals.get("__name__", "")
        for prefix, agent_id in _PATHS:
            if mod == prefix or mod.startswith(prefix + "."):
                return agent_id
        f = f.f_back
    return UNREGISTERED


@dataclass
class RunCtx:
    agent: str | None = None
    subject_type: str | None = None
    subject_id: str | None = None
    actor: str | None = None
    # the pinned prompt bundle of the run (ai_governance.resolver.Bundle.pin()): logical agent, bundle hash, revision
    # ids, invocation origin. None = a run made without a pinned bundle (shown as LEGACY_UNPINNED).
    pin: dict[str, Any] | None = None


_RUN: contextvars.ContextVar[RunCtx | None] = contextvars.ContextVar("agent_run", default=None)
_ACTOR: contextvars.ContextVar[str | None] = contextvars.ContextVar("agent_actor", default=None)


@contextlib.contextmanager
def acting(agent: str | None = None, subject: tuple[str, str] | str | None = None,
           actor: str | None = None, pin: dict[str, Any] | None = None) -> Iterator[None]:
    """Name the agent, what it acts on and for whom, for every model call in the block (inner blocks override);
    *pin* is the run's pinned prompt bundle (recorded with every model call of the block)."""
    outer = _RUN.get() or RunCtx()
    st, sid = (subject if isinstance(subject, tuple) else ("item", subject)) if subject else (None, None)
    token = _RUN.set(RunCtx(agent or outer.agent, st or outer.subject_type,
                            str(sid) if sid is not None else outer.subject_id, actor or outer.actor,
                            pin if pin is not None else outer.pin))
    try:
        yield
    finally:
        _RUN.reset(token)


def set_actor(user_id: str | None) -> contextvars.Token:
    return _ACTOR.set((user_id or "").strip() or None)


def current(explicit_agent: str | None = None) -> RunCtx:
    """Who is running now: the block's agent, else the one the provider was given, else the one inferred from the
    call stack."""
    ctx = _RUN.get() or RunCtx()
    agent = ctx.agent or explicit_agent or infer(3)
    return RunCtx(agent, ctx.subject_type, ctx.subject_id, ctx.actor or _ACTOR.get(), ctx.pin)


# ----------------------------------------------------------------------------------------------- store

DDL = """
CREATE TABLE IF NOT EXISTS ai_agent_run (
    id bigserial PRIMARY KEY,
    tenant_id text NOT NULL,
    agent_id text NOT NULL,
    feature text NOT NULL,
    subject_type text,
    subject_id text,
    actor_id text,
    model text,
    input_tokens integer NOT NULL DEFAULT 0,
    output_tokens integer NOT NULL DEFAULT 0,
    estimated boolean NOT NULL DEFAULT false,
    failed boolean NOT NULL DEFAULT false,
    duration_ms integer,
    started_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ai_agent_run_subject ON ai_agent_run (tenant_id, subject_id);
CREATE INDEX IF NOT EXISTS ai_agent_run_agent ON ai_agent_run (tenant_id, agent_id, started_at DESC);
-- Step 03: the pinned prompt bundle of a run (NULL on runs recorded before pinning: LEGACY_UNPINNED, never invented)
ALTER TABLE ai_agent_run ADD COLUMN IF NOT EXISTS logical_agent text;
ALTER TABLE ai_agent_run ADD COLUMN IF NOT EXISTS invocation_origin text;
ALTER TABLE ai_agent_run ADD COLUMN IF NOT EXISTS prompt_bundle_hash text;
ALTER TABLE ai_agent_run ADD COLUMN IF NOT EXISTS prompt_revisions jsonb;
"""


class PgStore:
    def __init__(self) -> None:
        self._ready = False
        self._lock = threading.Lock()

    def _conn(self):  # noqa: ANN202
        import psycopg  # noqa: PLC0415
        from psycopg.rows import dict_row  # noqa: PLC0415

        from auto_ontology.server import tenancy  # noqa: PLC0415

        return psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True, row_factory=dict_row, connect_timeout=5)

    def ensure(self) -> None:
        if self._ready:
            return
        with self._lock:
            if not self._ready:
                with self._conn() as c:
                    c.execute(DDL)
                self._ready = True

    def add(self, row: dict[str, Any]) -> None:
        self.ensure()
        cols = list(row)
        with self._conn() as c:
            c.execute(f"INSERT INTO ai_agent_run ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})",
                      [row[k] for k in cols])

    def runs(self, tenant_id: str, *, agent_id: str | None = None, subject_id: str | None = None,
             limit: int = 100) -> list[dict[str, Any]]:
        self.ensure()
        where, args = ["tenant_id=%s"], [tenant_id]
        if agent_id:
            where.append("agent_id=%s")
            args.append(agent_id)
        if subject_id:
            where.append("subject_id=%s")
            args.append(subject_id)
        with self._conn() as c:
            return c.execute(f"SELECT * FROM ai_agent_run WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT %s",
                             [*args, limit]).fetchall()

    def stats(self, tenant_id: str, days: int = 30) -> dict[str, dict[str, Any]]:
        self.ensure()
        with self._conn() as c:
            rows = c.execute(
                "SELECT agent_id, count(*) AS runs, count(*) FILTER (WHERE failed) AS failed, "
                "sum(input_tokens + output_tokens) AS tokens, coalesce(sum(input_tokens), 0) AS tin, "
                "coalesce(sum(output_tokens), 0) AS tout, "
                "count(*) FILTER (WHERE input_tokens + output_tokens > 0) AS with_tokens, "
                "count(*) FILTER (WHERE estimated) AS estimated, max(started_at) AS last_run FROM ai_agent_run "
                "WHERE tenant_id=%s AND started_at > now() - make_interval(days => %s) GROUP BY agent_id",
                (tenant_id, days)).fetchall()
        return {r["agent_id"]: r for r in rows}


STORE: Any = PgStore()


def record(tenant_id: str, feature: str, ctx: RunCtx, *, model: str | None, input_tokens: int, output_tokens: int,
           estimated: bool, failed: bool, duration_ms: int | None) -> None:
    """Record one run of an agent (never raises: a failing store must not take the AI features down)."""
    try:
        import json  # noqa: PLC0415

        pin = ctx.pin or {}
        STORE.add({"tenant_id": tenant_id, "agent_id": ctx.agent or UNREGISTERED, "feature": feature,
                   "subject_type": ctx.subject_type, "subject_id": ctx.subject_id, "actor_id": ctx.actor,
                   "model": model, "input_tokens": max(0, int(input_tokens)), "output_tokens": max(0, int(output_tokens)),
                   "estimated": estimated, "failed": failed, "duration_ms": duration_ms,
                   "logical_agent": pin.get("agent_id"), "invocation_origin": pin.get("origin"),
                   "prompt_bundle_hash": pin.get("bundle_hash"),
                   "prompt_revisions": json.dumps(pin["revisions"]) if pin.get("revisions") else None})
    except Exception:  # noqa: BLE001
        logger.warning("agents: a run could not be recorded", exc_info=True)


def usage(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Runs, tokens and cost over 30 days from ``ai_agent_run`` stats rows (``STORE.stats``), summed. The run table
    stores tokens, not money: the cost is derived as tokens × the configured price (ai_budget: AI_COST_PER_1K_INPUT
    and AI_COST_PER_1K_OUTPUT), and ``cost_basis`` says so. Runs without token counts are counted, never priced:
    with none at all the tokens and cost are None ("not recorded")."""
    from auto_ontology.server.ai_budget import _cost, _env_float  # noqa: PLC0415

    runs = sum(int(r.get("runs") or 0) for r in rows)
    tin = sum(int(r.get("tin") or 0) for r in rows)
    tout = sum(int(r.get("tout") or 0) for r in rows)
    priced = sum(int(r.get("with_tokens") or 0) for r in rows)
    estimated = sum(int(r.get("estimated") or 0) for r in rows)
    last = max((r["last_run"] for r in rows if r.get("last_run")), default=None)
    recorded = priced > 0
    p_in, p_out = _env_float("AI_COST_PER_1K_INPUT", 0.005), _env_float("AI_COST_PER_1K_OUTPUT", 0.025)
    return {
        "runs_30d": runs, "failed_30d": sum(int(r.get("failed") or 0) for r in rows),
        "input_tokens_30d": tin if recorded else None, "output_tokens_30d": tout if recorded else None,
        "tokens_30d": tin + tout if recorded else None,
        "cost_30d_usd": round(_cost(tin, tout), 4) if recorded else None,
        "runs_with_tokens_30d": priced, "runs_estimated_30d": estimated,
        "cost_basis": f"Derived: input tokens × ${p_in:g} per 1,000 + output tokens × ${p_out:g} per 1,000 "
                      "(the configured price; ai_agent_run stores tokens, not money)"
                      + (f"; {estimated} of {runs} runs have tokens estimated from characters" if estimated else "")
                      + (f"; {runs - priced} runs recorded no tokens and are not priced" if runs - priced else ""),
        "last_run": last.isoformat() if hasattr(last, "isoformat") else last,
    }


def module_roster(tenant: Any, module_id: str, stats: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """THE list of a module's agents (owner, 20 Nov 2026: "de agents zijn niet gelijk"): what the feature table, the
    module card's agent list and the Agent Store all read. One agent per feature (the team agent its feature names in
    module.yaml), the team agents that work across the module, the module's own helpers (its yaml agents with a
    figure of their own), each with a unique person; a yaml agent that ``serves`` a team agent is that agent's runtime
    and counts in its row; deprecated agents in their own list. Runs, tokens and cost from ai_agent_run."""
    from auto_ontology.harness.sidekick import team  # noqa: PLC0415

    stats = STORE.stats(tenant.tenant_id) if stats is None else stats
    yaml_agents = [a for a in module_agents((module_id,))]
    served: dict[str, list[str]] = {}
    for a in yaml_agents:
        if a.serves and a.status != "deprecated":
            served.setdefault(a.serves, []).append(a.id)
    try:
        from modules._platform import registry  # noqa: PLC0415

        mod = registry.get(module_id)
        features = list((mod.manifest.get("features") if mod else None) or [])
    except Exception:  # noqa: BLE001
        features = []
    feature_of = {str(f.get("agent")): f for f in features if f.get("agent")}

    def row(key: str, ids: list[str], person: str | None, figure: str | None, title: str, role: str, kind: str,
            feature: dict[str, Any] | None, authority: str, status: str) -> dict[str, Any]:
        return {"key": key, "ids": ids, "person": person, "figure": figure, "title": title, "role": role,
                "kind": kind, "feature_code": str(feature.get("code")) if feature else None,
                "feature_name": feature.get("name") if feature else None, "authority": authority, "status": status,
                "table": "ai_agent_run", **usage([stats[i] for i in ids if i in stats])}

    agents: list[dict[str, Any]] = []
    for m in team.TEAM:
        place = team.store_place(m.id)
        if place[0] != module_id:
            continue
        f = feature_of.get(m.id)
        ids = [f"cos.{m.id}", *served.get(m.id, [])]
        agents.append(row(f"team:{m.id}", ids, m.figure.capitalize(), m.figure, m.name, m.role,
                          "feature" if f else "across", f, "propose", "active"))
    agents.sort(key=lambda r: (r["kind"] != "feature", r["feature_code"] or "", r["title"]))
    have = {r["feature_code"] for r in agents if r["feature_code"]}
    feat_names = {str(f.get("code")): f for f in features}
    try:
        from modules._platform import catalogue as product  # noqa: PLC0415

        for pm in product.catalogue()["modules"]:
            if pm["id"] == module_id:
                feat_names.update({f["code"]: {"code": f["code"], "name": f["name"]} for f in pm["features"]})
    except Exception:  # noqa: BLE001
        pass
    soon = [row(f"reg:{a.id}", [a.id], a.person, a.figure, a.name.split(" — ")[-1], a.purpose, "coming_soon",
                feat_names.get(a.store_feature or "", {"code": a.store_feature, "name": None}), a.authority,
                COMING_SOON) | {"derived": a.derived, "source": a.source}
            for a in coming_soon() if a.store_module == module_id and a.store_feature not in have]
    helpers = [row(f"reg:{a.id}", [a.id], a.figure.capitalize() if a.figure else None, a.figure,
                   a.name.split(" — ")[-1].capitalize(), a.purpose, "helper", None, a.authority, a.status)
               for a in yaml_agents if a.status != "deprecated" and not a.serves]
    deprecated = [row(f"reg:{a.id}", [a.id], None, None, a.name.split(" — ")[-1].capitalize(), a.purpose,
                      "deprecated", None, a.authority, "deprecated") for a in yaml_agents if a.status == "deprecated"]
    working = [*agents, *helpers]
    return {"agents": working, "coming_soon": soon, "deprecated": deprecated,
            "total": usage([stats[i] for r in working for i in r["ids"] if i in stats])}


def public_run(r: dict[str, Any], names: dict[str, Any] | None = None) -> dict[str, Any]:
    out = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in r.items()}
    out["table"] = "ai_agent_run"
    out["agent_name"] = name_of(r.get("agent_id"))
    # a run without a pinned bundle (every run before Step 03, and calls outside the governed paths) says so
    out["pin_label"] = "PINNED" if r.get("prompt_bundle_hash") else "LEGACY_UNPINNED"
    if names is not None and r.get("actor_id"):
        out["actor_name"] = (names.get(r["actor_id"]) or {}).get("name") or r["actor_id"]
    return out


# ----------------------------------------------------------------------------------------------- routes

router = APIRouter()


def _people(tenant_id: str) -> dict[str, Any]:
    try:
        from auto_ontology.server.work.items import people  # noqa: PLC0415

        return people(tenant_id)
    except Exception:  # noqa: BLE001
        return {}


def catalogue(tenant: Any) -> dict[str, Any]:
    """Every default agent and every module's agents; ``active`` when the organisation has it (module switched on)."""
    stats = STORE.stats(tenant.tenant_id)
    on = set(getattr(tenant, "modules", ()) or ())
    agents = []
    for a in [*PLATFORM, *module_agents(), *coming_soon()]:
        s = stats.get(a.id)
        agents.append({**a.public(), "active": a.kind == "default" or a.scope in on, **usage([s] if s else [])})
    unreg = stats.get(UNREGISTERED)
    return {"tenant_id": tenant.tenant_id, "organisation": tenant.display_name, "table": "ai_agent_run",
            "agents": agents, "unregistered_runs_30d": int(unreg["runs"]) if unreg else 0,
            "store_modules": store_modules()}


@router.get("/admin/agents")
async def admin_agents(request: Request) -> dict[str, Any]:
    """The caller's organisation's agents with their runs over 30 days (administrators)."""
    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenant = await run_in_threadpool(tenancy.require, request)
    uid = (request.headers.get(tenancy.USER_HEADER) or "").strip()
    if not await run_in_threadpool(tenancy.is_org_admin, uid, tenant.tenant_id):
        await run_in_threadpool(tenancy.record_denial, uid or None, tenant.tenant_id, "admin:agents", "admin")
        raise HTTPException(403, "Administrators of this organisation only.")
    return await run_in_threadpool(catalogue, tenant)


@router.get("/agents")
async def agents(request: Request) -> dict[str, Any]:
    """The organisation's registered agents (every member may see who works on their data)."""
    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenant = await run_in_threadpool(tenancy.require, request)
    return {"tenant_id": tenant.tenant_id, "agents": [a.public() for a in for_tenant(tenant)]}


@router.get("/agents/runs")
async def agent_runs(request: Request, subject_id: str | None = None, agent_id: str | None = None,
                     limit: int = 100) -> dict[str, Any]:
    """The agents' runs in the caller's organisation: the audit trail every member sees."""
    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenant = await run_in_threadpool(tenancy.require, request)
    rows = await run_in_threadpool(STORE.runs, tenant.tenant_id, agent_id=agent_id, subject_id=subject_id,
                                   limit=max(1, min(int(limit), 500)))
    names = await run_in_threadpool(_people, tenant.tenant_id)
    return {"runs": [public_run(r, names) for r in rows]}


def install(app: Any) -> None:
    """The routes, and the request's user as the actor of every agent run made while serving it."""
    from auto_ontology.server import tenancy  # noqa: PLC0415

    app.include_router(router, prefix="/api", tags=["agents"])
    # the Agent Store's data picker and the versions of agents, skills and tools (owner, 20 Nov 2026)
    from auto_ontology.server import agent_data, versions  # noqa: PLC0415

    app.include_router(agent_data.router, prefix="/api", tags=["agents"])
    app.include_router(versions.router, prefix="/api", tags=["agents"])

    @app.middleware("http")
    async def _actor(request: Request, call_next):  # noqa: ANN001, ANN202
        token = set_actor(request.headers.get(tenancy.USER_HEADER))
        try:
            return await call_next(request)
        finally:
            _ACTOR.reset(token)
