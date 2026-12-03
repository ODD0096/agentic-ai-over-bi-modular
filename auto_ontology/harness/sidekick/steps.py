"""The steps a person sees while the Sidekick works (ADR-21 §3): one line per tool call, an icon, a plain label, the
time and the state. The icon names are Tabler outline icons, which the chat UI already uses."""

from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Literal

StepStatus = Literal["running", "done", "failed", "refused", "waiting"]

# capability or tool id -> (icon, label in en, label in nl)
LOOK: dict[str, tuple[str, str, str]] = {
    "data.sql_read": ("database", "Read the data", "Data gelezen"),
    "metric.read": ("ruler-measure", "Read a metric definition", "Metricdefinitie gelezen"),
    "forecast.read": ("trending-up", "Read the forecast", "Forecast gelezen"),
    "variance.read": ("chart-bar", "Read the variances", "Afwijkingen gelezen"),
    "scenario.preview": ("git-branch", "Computed a scenario", "Scenario doorgerekend"),
    "fpa.plan.read": ("report-money", "Read the financial plan", "Financieel plan gelezen"),
    "brain.read": ("brain", "Read the Company Brain", "Company Brain gelezen"),
    "ontology.search": ("book", "Looked up definitions", "Definities opgezocht"),
    "knowledge.search": ("file-search", "Searched your documents", "In je documenten gezocht"),
    "knowledge.fetch_evidence": ("file-text", "Opened a passage", "Passage geopend"),
    "web.search": ("world-search", "Searched the web", "Op het web gezocht"),
    "memory.read": ("brain", "Used your memories", "Herinneringen gebruikt"),
    "finance.verify": ("shield-check", "Checked the figures", "Cijfers gecontroleerd"),
    "ask_user": ("message-question", "Asked you", "Aan jou gevraagd"),
    "call_agents": ("users", "Called the team", "Het team ingeschakeld"),
    "ai_function.variance_commentary": ("sparkles", "Drafted the commentary (one call, no tools)",
                                        "Commentaar opgesteld (één aanroep, geen tools)"),
    "work.decisions.read": ("checklist", "Read your open decisions in Work", "Je open besluiten in Work gelezen"),
    "answer.check": ("shield-check", "Checked the answer before sending", "Antwoord gecontroleerd voor verzenden"),
    "answer.revise": ("refresh", "Corrected the answer", "Antwoord gecorrigeerd"),
    "propose.document": ("file-plus", "Draft document", "Conceptdocument"),
    "propose.task": ("square-check", "Draft task", "Concepttaak"),
    "propose.project": ("folder-plus", "Draft project", "Conceptproject"),
    "propose.dashboard": ("layout-dashboard", "Draft dashboard", "Conceptdashboard"),
    "propose.scenario": ("git-branch", "Draft scenario", "Conceptscenario"),
    "propose.memory": ("brain", "Something to remember", "Iets om te onthouden"),
}


@dataclass
class Step:
    tool: str
    icon: str
    label: str
    status: StepStatus = "running"
    ms: int = 0
    detail: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def event(self) -> dict[str, Any]:
        return {"type": "tool_step", **asdict(self)}


class Steps:
    """Collects the run's steps and hands each change to *emit* (the chat stream), never raising into the run."""

    def __init__(self, emit: Callable[[dict[str, Any]], None] | None = None, lang: str = "en") -> None:
        self.items: list[Step] = []
        self._emit = emit
        self._lang = lang

    def _send(self, step: Step) -> None:
        if self._emit is None:
            return
        try:
            self._emit(step.event())
        except Exception:  # noqa: BLE001 — a closed stream must not break the run
            pass

    def start(self, tool: str, label: str | None = None) -> tuple[Step, float]:
        icon, en, nl = LOOK.get(tool, ("tool", tool, tool))
        step = Step(tool=tool, icon=icon, label=label or (nl if self._lang == "nl" else en))
        self.items.append(step)
        self._send(step)
        return step, time.perf_counter()

    def end(self, step: Step, started: float, status: StepStatus, detail: str = "") -> None:
        step.status = status
        step.ms = int((time.perf_counter() - started) * 1000)
        step.detail = detail[:500]
        self._send(step)

    def tool_ids(self) -> list[str]:
        # the check before the answer is not a tool the answer used
        return [s.tool for s in self.items if s.status != "refused" and not s.tool.startswith("answer.")]
