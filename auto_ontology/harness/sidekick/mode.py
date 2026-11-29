"""How a Chief of Staff question is answered: the execution mode (Harness V3.1 H3, FF-H3-01).

Four modes (docs/architecture/HARNESS_V3_UPGRADE_IMPLEMENTATION.md §3):

* ``DIRECT`` — a read of a certified figure (an approved forecast, the released outlook, an accepted variance). It is
  read from the Company Brain through ``brain.read`` and written out in code: no model runs, nothing is estimated
  (journey 01: "no agent for a simple read").
* ``WORKFLOW`` — starting, approving or publishing a governed process (the annual budget, the Latest Estimate,
  variance commentary). That is done in its Workspace or in Work by the person who holds the role; the Chief of
  Staff points there and starts nothing (COS-05D).
* ``AI_FUNCTION`` — one bounded model task: a draft commentary on one certified variance (FF-H3-02). The Variance &
  Commentary Agent writes it in a single call with no tools, from the certified fact only; its figures are checked in
  code and a draft with a figure that is not in the fact is not shown. Nothing is saved.
* ``AGENT`` — everything else: the Chief of Staff's own investigation with its tools and team.

The choice is made on the server from the person's own words, before any model runs, and is deliberately narrow: a
question that asks why, compares, explains or needs a draft is never ``DIRECT``; a follow-up or a question with screen
context is always ``AGENT``. When ``DIRECT`` finds no certified fact that matches, the question goes to the agent and
the result says so. English and Dutch cue words.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Mode = Literal["DIRECT", "AI_FUNCTION", "WORKFLOW", "AGENT"]

# a question that needs reasoning, a comparison or a draft: never a direct read
_INVESTIGATE = re.compile(
    r"\b(why|how come|explain|explanation|driver|drivers|cause|caused|root cause|compare|compared|comparison|versus|"
    r"vs|against|trend|scenario|what if|what-if|sensitivity|deck|presentation|slides?|commentary|summari[sz]e|draft|"
    r"write|analy[sz]e|analysis|investigate|recommend|should|risk|impact|waarom|verklaar|verklaring|oorzaak|"
    r"vergelijk|vergeleken|tegenover|scenario|wat als|analyseer|analyse|schrijf|samenvatting|advies|moeten)\b"
)
_VALUE = re.compile(
    r"\b(what is|what's|whats|what was|what are|what will|give me|show me|show|tell me|how much|how many|"
    r"value of|figure for|wat is|wat was|wat zijn|geef|toon|laat zien|hoeveel|hoe hoog|hoe groot)\b"
)
# the certified objects a direct read serves, most specific first
_KINDS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("released_outlook", re.compile(r"\b(released outlook|outlook|latest estimate|le|vrijgegeven outlook|"
                                    r"laatste schatting)\b")),
    ("variance_case", re.compile(r"\b(certified|accepted|approved|closed|gecertificeerde|geaccepteerde|"
                                 r"goedgekeurde)\b.{0,40}\b(variance|variances|afwijking|afwijkingen)\b")),
    ("approved_forecast", re.compile(r"\b(approved|official|certified|published|goedgekeurde|officiele)\b.{0,40}"
                                     r"\b(forecast|forecasts|prognose|voorspelling)\b|\b(forecast|prognose)\b")),
)

# a draft commentary on a variance: one bounded call of the Variance & Commentary Agent (AI_FUNCTION)
_DRAFT = re.compile(r"\b(draft|write|prepare|propose|suggest|schrijf|maak|stel)\b.{0,60}\b(commentary|comment|comments|"
                    r"toelichting|commentaar)\b")
_VARIANCE = re.compile(r"\b(variance|variances|afwijking|afwijkingen)\b")
# a question about a process that asks for reasoning, not for the process: the agent answers it
_REASON = re.compile(r"\b(why|how come|explain|should|compare|what if|what-if|waarom|verklaar|moeten|vergelijk|"
                     r"wat als)\b")
# starting or deciding a governed process: its Workspace (the FP&A project wizard) or Work
_START = re.compile(r"\b(start|starts|starting|launch|kick off|kick-off|begin|create|set up|initiate|"
                    r"starten|start de|begin de|maak|opzetten|aanmaken)\b")
_DECIDE = re.compile(r"\b(approve|approved by me|publish|release|submit|sign off|sign-off|accept|reject|freeze|"
                     r"goedkeuren|keur|publiceer|publiceren|vrijgeven|indienen|accepteer|afwijzen|bevriezen)\b")
# (pattern, Workspace template key, name) — the Budgeting & FP&A Workspaces a person starts in the project wizard
_PROCESSES: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"\b(targets?|assumptions?|doelen|aannames)\b"), "W01", "Targets & assumptions (WS1)"),
    (re.compile(r"\b(annual budget|budget cycle|budget|budgets|begroting|jaarbudget)\b"), "W02",
     "Annual budget (WS2)"),
    (re.compile(r"\b(interval close|close|afsluiting)\b"), "W03", "Interval close (WS3)"),
    (re.compile(r"\b(variance commentary|commentary|toelichting)\b"), "W04", "Variance commentary (WS4)"),
    (re.compile(r"\b(latest estimate|le|reforecast|rolling forecast|forecast cycle|outlook|laatste schatting)\b"),
     "W05", "Forecast / Latest Estimate (WS5)"),
)


# FF-H3-04: DIRECT reads of the plan's full-year KPIs (fpa.plan.read) and of the dashboard's variance result
# (variance.read) — typed engine reads, said to be working figures unless the Company Brain certifies them
_PLAN_KPIS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bebitda margin\b"), "ebitda_margin_fy_pct"),
    (re.compile(r"\bebitda\b"), "ebitda_fy"),
    (re.compile(r"\b(net profit|net income|nettowinst)\b"), "net_profit_fy"),
    (re.compile(r"\b(revenue|revenues|omzet)\b"), "revenue_fy"),
    (re.compile(r"\b(minimum cash|lowest cash|minimale kas)\b"), "min_closing_cash"),
    (re.compile(r"\b(closing cash|cash at the end|eindkas)\b"), "closing_cash_end"),
)
_PLAN = re.compile(r"\b(plan|financial plan|three-statement|full year|full-year|fy|fy ?20\d\d|horizon|landing|"
                   r"heel jaar|volledig jaar)\b")
_VARIANCE_READ = re.compile(r"\b(variance|variances|afwijking|afwijkingen|actual vs budget|over budget|under budget|"
                            r"(vs\.?|versus|against|compared (with|to)|tegenover) (the )?(budget|forecast|prior year|"
                            r"last year|begroting))\b")
# a comparison the variance result already holds: not a reason to investigate
_COMPARATOR = re.compile(r"\b(vs\.?|versus|against|compared (with|to)|tegenover) (the )?(budget|forecast|prior year|"
                         r"last year|begroting)\b")
_CERTIFIED_WORDS = re.compile(r"\b(certified|accepted|approved|closed|gecertificeerde|geaccepteerde|goedgekeurde)\b")
_PERIODS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(ytd|year to date|year-to-date|dit jaar tot nu)\b"), "ytd"),
    (re.compile(r"\b(last month|this month|mom|month|vorige maand|deze maand|maand)\b"), "mom"),
)
_COMPARISONS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(prior year|last year|vorig jaar)\b"), "prior_year"),
    (re.compile(r"\b(forecast|prognose)\b"), "forecast"),
    (re.compile(r"\b(budget|begroting)\b"), "budget"),
)


@dataclass(frozen=True)
class Resolution:
    mode: Mode
    task_type: str
    reason: str
    #: DIRECT: the brain.read arguments (kind, period)
    read: dict[str, Any] = field(default_factory=dict)
    #: WORKFLOW: where the person does it — {"href", "name", "action"}
    workflow: dict[str, str] = field(default_factory=dict)

    def view(self) -> dict[str, Any]:
        return asdict(self)


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.casefold())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip()


_MONTHS = {m: i for i, m in enumerate(
    ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
     "december"), start=1)} | {m: i for i, m in enumerate(
    ("januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september", "oktober", "november",
     "december"), start=1)} | {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), start=1)}
_ISO = re.compile(r"\b(20\d\d)-(0[1-9]|1[0-2])\b")
_NAMED = re.compile(r"\b(" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\.? (20\d\d)\b")


def period_of(text: str) -> str | None:
    """A single month the question names (2026-10, "October 2026", "okt 2026" is not matched), or None."""
    t = _norm(text)
    if m := _ISO.search(t):
        return f"{m.group(1)}-{m.group(2)}"
    if m := _NAMED.search(t):
        return f"{m.group(2)}-{_MONTHS[m.group(1)]:02d}"
    return None


def resolve(message: str, *, follow_up: bool = False, has_context: bool = False) -> Resolution:
    """The mode for the person's own *message* (see the module docstring)."""
    t = _norm(message)
    if follow_up or has_context:
        why = "a follow-up to the earlier answer" if follow_up else "the question comes with what is on screen"
        return Resolution("AGENT", "investigative", f"The Chief of Staff answers: {why}.")
    if _DRAFT.search(t) and _VARIANCE.search(t) and not _REASON.search(t):
        read = {"kind": "variance_case"} | ({"period": p} if (p := period_of(t)) else {})
        return Resolution("AI_FUNCTION", "variance_commentary",
                          "A draft commentary on one certified variance: one call of the Variance & Commentary Agent, "
                          "no tools.", read=read)
    # the comparison a variance read already holds ("against budget") does not make the question an investigation
    investigative = bool(_INVESTIGATE.search(_COMPARATOR.sub(" ", t)))
    if not _REASON.search(t) and (_DECIDE.search(t) or _START.search(t)):
        for pat, key, name in _PROCESSES:
            if pat.search(t):
                if _DECIDE.search(t):
                    return Resolution("WORKFLOW", "process_decision",
                                      "Approvals and releases are made in Work by the person who holds the role.",
                                      workflow={"href": "/work", "name": "Work", "action": "decide"})
                return Resolution("WORKFLOW", "process_start",
                                  f"{name} is started in its Workspace, not in chat.",
                                  workflow={"href": f"/projects?new={key}", "name": name, "action": "start"})
    if not investigative and _VALUE.search(t) and period_of(t) is None:
        kpi = next((k for pat, k in _PLAN_KPIS if pat.search(t)), None)
        if kpi and _PLAN.search(t) and not _VARIANCE_READ.search(t):
            return Resolution("DIRECT", "plan_read", "A full-year figure of the plan is read from the plan engine: "
                              "no agent is needed.", read={"source": "plan", "kpi": kpi})
        if _VARIANCE_READ.search(t) and not _CERTIFIED_WORDS.search(t):
            read = {"source": "variance"}
            if p := next((k for pat, k in _PERIODS if pat.search(t)), None):
                read["period"] = p
            if c := next((k for pat, k in _COMPARISONS if pat.search(t)), None):
                read["comparison"] = c
            return Resolution("DIRECT", "variance_read", "The dashboard's variance result is read: no agent is "
                              "needed.", read=read)
    if not investigative and _VALUE.search(t):
        for kind, pat in _KINDS:
            if pat.search(t):
                read: dict[str, Any] = {"kind": kind}
                if p := period_of(t):
                    read["period"] = p
                return Resolution("DIRECT", "certified_read",
                                  "A certified figure is read from the Company Brain: no agent is needed.", read=read)
    return Resolution("AGENT", "investigative", "The Chief of Staff investigates with its tools and team.")
