"""The chat home for any tenant with a dashboard pack: proactive cards and suggested questions.

Cards are the largest movements among the pack's headline figures (every dashboard's `kpis` tile), worst first. Their
sentences are written from the rows by code, so each number on a card is a row value or a stated difference of two
row values. Suggested questions come from the model with the tenant's own catalog (tables, columns and descriptions);
they hold no figures and are stored per tenant, catalog version and conversation state.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from typing import Any

import psycopg
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from auto_ontology.server import tenancy
from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output

from . import dashboards, tenantdb

logger = logging.getLogger(__name__)
_cards: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_lock = threading.Lock()


def fmt(v: float | None, f: str, unit: str = "", money: str = "$") -> str:
    """A figure as the dashboards show it; money in the dashboard's own currency symbol (``money``)."""
    if v is None:
        return "—"
    a = abs(v)
    if f == "money" or f == "money2":
        if f == "money2" or a < 1e3:
            return f"{'−' if v < 0 else ''}{money}{a:,.2f}"
        for div, s in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
            if a >= div:
                n = a / div
                return f"{'−' if v < 0 else ''}{money}{n:.2f}{s}" if n < 10 else f"{'−' if v < 0 else ''}{money}{n:,.1f}{s}"
    if f in ("pct", "pct2"):
        return f"{v * 100:.{2 if f == 'pct2' else 1}f}%"
    if f == "number1":
        return f"{v:,.1f}" + (f" {unit}" if unit else "")
    if f == "number2":
        return f"{v:,.2f}" + (f" {unit}" if unit else "")
    return f"{v:,.0f}" + (f" {unit}" if unit and unit not in ("USD", "%") else "")


MIN_MOVE = 0.01  # a headline figure that moved less than 1% is not news


def cards(tenant: tenancy.Tenant, period: str | None = None) -> list[dict[str, Any]]:
    """Up to three headline movements, worst first, each linking to its dashboard."""
    period = period or dashboards.default_period(dashboards.pack_for(tenant))
    key = f"{tenant.tenant_id}:{period}:{tenantdb.catalog_version(tenant.catalog_database)}"
    hit = _cards.get(key)
    if hit and time.time() - hit[0] < 900:
        return hit[1]
    pack = dashboards.pack_for(tenant)
    found = []
    for d in dashboards.visible_dashboards(tenant, pack):
        data = dashboards.dashboard(tenant, d["id"], period, {})
        kp = next((t for t in data["tiles"] if t["type"] == "kpis"), None)
        wanted = list((kp or {}).get("cards") or [])
        for r in (kp or {}).get("rows", []):
            v, p = r.get("value"), r.get("prev")
            if v is None or p in (None, 0) or r.get("better") == "flat" or (wanted and r.get("label") not in wanted):
                continue
            change = (float(v) - float(p)) / abs(float(p))
            worse = (change < 0) if r.get("better") == "up" else (change > 0)
            rank = wanted.index(r["label"]) if r.get("label") in wanted else len(wanted)
            found.append({"d": d, "r": r, "change": change, "worse": worse, "rank": rank})
    # per dashboard its first listed figure that moved; then worst movements first (capped, so one extreme ratio
    # does not crowd out the rest)
    found.sort(key=lambda x: (x["rank"], not x["worse"], -min(abs(x["change"]), 1.0)))
    # one card per dashboard when there are three or more; with fewer dashboards, several figures of each
    n_dash = max(1, len({x["d"]["id"] for x in found}))
    per_dash = 1 if n_dash >= 3 else -(-3 // n_dash)
    taken: dict[str, int] = {}
    picked = []
    for x in found:
        if abs(x["change"]) >= MIN_MOVE and taken.get(x["d"]["id"], 0) < per_dash:
            taken[x["d"]["id"]] = taken.get(x["d"]["id"], 0) + 1
            picked.append(x)
    found = sorted(picked, key=lambda x: (not x["worse"], -min(abs(x["change"]), 1.0)))
    snapshot = pack.get("period_basis") == "snapshot"
    out = []
    for x in found:
        r = x["r"]
        f, unit = r.get("format") or "number", r.get("unit") or ""
        # the dashboard's own currency (EUR, AED …), never a default "$"
        from . import insights  # noqa: PLC0415

        money = insights.money_symbol(pack, x["d"]["id"])
        val, prv = fmt(float(r["value"]), f, unit, money), fmt(float(r["prev"]), f, unit, money)
        rel = f" {abs(x['change']) * 100:.1f}%" if abs(x["change"]) <= 1 and float(r["prev"]) > 0 else ""
        if r.get("vs"):
            # the row says what it is compared with (e.g. "budget, Jan – Oct 2026"): the card says the same
            side = "above" if float(r["value"]) > float(r["prev"]) else "below"
            text = f"{r['label']} is {val},{rel} {side} {prv} {r['vs']}."
        else:
            verb = "rose" if float(r["value"]) > float(r["prev"]) else "fell"
            text = (f"{r['label']} {verb}{rel} to {val}, "
                    + (f"from {prv} at the start of the period ({dashboards.period_label(pack, period)})."
                       if snapshot else
                       f"from {prv} in the previous {dashboards.period_label(pack, period).lower()}."))
        sev = "high" if x["worse"] and abs(x["change"]) >= 0.1 else "medium" if x["worse"] else "low"
        out.append({"tile": x["d"]["id"], "tile_name": x["d"]["title"], "headline": text, "severity": sev,
                    "href": f"/dashboards/{x['d']['id']}", "derived": f"({r['label']} this period − previous) ÷ previous",
                    "generated_at": None})
        if len(out) == 3:
            break
    with _lock:
        _cards[key] = (time.time(), out)
    return out


class Suggestions(BaseModel):
    questions: list[str] = Field(description="Short, specific questions a business user would ask of this data")


SYSTEM = """You suggest questions a business user could ask an analyst agent about their organisation's data.
The organisation: {brief}.
Rules:
- Each question is short (under 16 words), specific and answerable from the tables below with one query.
- Use business words (the table and column descriptions), never table or column names.
- No figures in the questions. Prefer questions about changes, comparisons, drivers and rankings.
- Never mention credit risk, banking or any other industry than the organisation's own.

Tables:
{schema}"""


# With the Chief of Staff on (product owner, 19 Nov 2026: the starter questions show how far it goes): one question of
# each kind of work it does, written for the organisation's own data.
COS_STARTERS = """Suggest exactly {count} first questions that show what the Chief of Staff and its team of finance
agents can do, one of each kind, in this order:
1. An analysis for the team: why a key figure changed, and what that means for a decision (reforecast, budget, risk).
2. A what-if on a driver of the business (a price, a volume, a rate), with its effect on a key figure this year.
3. The approved forecast against the actuals so far, and whether the gap is inside its band.
4. A request to make something the person keeps: a dashboard of key figures by month, or a task to follow up an issue.
Each under 20 words, in business words. A driver change may be given as a percentage or a price; no other figures."""


# The top agents on the empty chat (owner, 20 Nov 2026, from a reference "Agents" grid): forecasting, scenario planning,
# and budgeting with variance. Each card is one or two team agents (sidekick/team.py); its questions are written for the
# organisation's own data and are work that needs the agent's own method, not a single read (the lead does those).
AGENT_CARDS: tuple[dict[str, Any], ...] = (
    {"id": "forecasting", "name": "Forecasting Agent", "subtitle": "Reforecasts & approved forecasts",
     "members": ("planning_forecasting",), "figure": "noura",
     "ask": "a reforecast or the approved forecast: where the year lands against budget, the forecast against the "
            "actuals and its band, what moved the latest estimate"},
    {"id": "scenario", "name": "Scenario Planning Agent", "subtitle": "What-ifs on the business drivers",
     "members": ("scenario_planning",), "figure": "youssef",
     "ask": "a what-if on a driver (a price, a volume, a rate or a cost) and its effect on a key figure this year, "
            "or a comparison of a low, base and high case"},
    {"id": "budget_variance", "name": "Budgeting & Variance Agent", "subtitle": "Budgets, commitments & variances",
     "members": ("budget_control", "variance_commentary"), "figure": "faisal",
     "ask": "a variance against budget explained by its drivers with commentary, budget headroom after commitments, "
            "or which budgets or projects will overrun"},
)

AGENT_QUESTIONS = """Suggest exactly 3 questions for each of these finance agents of the Chief of Staff's team. Each
question is work that needs the agent's own method, more than reading one figure:
{agents}
The FIRST question of each agent is team work (owner, 20 Nov 2026): it needs this agent's method AND another agent's
in one answer (a variance explained by its drivers and what it does to the full-year forecast; a what-if on a driver
and the budget lines it puts over; a reforecast and the commentary on what moved it). It names its period (a month,
a quarter or the year, from the data) so it can run at once.
Each under 18 words, in business words. A driver change may be given as a percentage or a price; no other figures."""


class AgentQuestions(BaseModel):
    forecasting: list[str] = Field(description="3 questions for the forecasting agent")
    scenario: list[str] = Field(description="3 questions for the scenario planning agent")
    budget_variance: list[str] = Field(description="3 questions for the budgeting and variance agent")


def agent_cards(tenant: tenancy.Tenant) -> list[dict[str, Any]]:
    """The empty chat's agent grid: each card's name, what it does, whether its agents are switched on (Admin → Agents
    → Chief of Staff team) and three questions for the organisation's own data (cached per data version)."""
    from auto_ontology.harness.sidekick import settings as sk_settings  # noqa: PLC0415

    from . import refresh  # noqa: PLC0415

    cfg = sk_settings.values(tenant.tenant_id)
    version = tenantdb.catalog_version(tenant.catalog_database)
    data = refresh.current_stamp(tenant.tenant_id)
    key = "a2:" + hashlib.sha256(json.dumps([tenant.tenant_id, version, data, [c["id"] for c in AGENT_CARDS]],
                                           sort_keys=True).encode()).hexdigest()[:32]
    row = _db("SELECT payload FROM suggestion_cache WHERE key=%s", (key,), one=True)
    questions: dict[str, list[str]] = row[0] if row and row[0] else {}
    if not questions:
        from auto_ontology.server import ai_budget  # noqa: PLC0415

        system = SYSTEM.format(brief=tenant.domain_brief, schema=tenantdb.schema_text(tenant.catalog_database)).replace(
            "answerable from the tables below with one query", "about the tables below")
        ask = AGENT_QUESTIONS.format(agents="\n".join(f"- {c['id']} ({c['name']}): {c['ask']}" for c in AGENT_CARDS))
        with ai_budget.for_tenant(tenant.tenant_id, "suggestions"):
            out = invoke_with_structured_output(get_llm_client(max_tokens=1024),
                                                [SystemMessage(content=system), HumanMessage(content=ask)], AgentQuestions)
        if out is not None:
            questions = {c["id"]: [q.strip() for q in getattr(out, c["id"]) if q.strip()][:3] for c in AGENT_CARDS}
            if all(questions.values()):
                _db("INSERT INTO suggestion_cache (key, tenant_id, payload) VALUES (%s, %s, %s) ON CONFLICT (key) DO NOTHING",
                    (key, tenant.tenant_id, json.dumps(questions)))
    return [{"id": c["id"], "name": c["name"], "subtitle": c["subtitle"], "figure": c["figure"],
             "members": list(c["members"]),
             "on": all(cfg.get(f"team.{m}", True) for m in c["members"]),
             "questions": questions.get(c["id"], []),
             # the first question is team work: the Chief of Staff calls more than one agent for it
             "team_question": 0} for c in AGENT_CARDS]


def _chief_of_staff_on(tenant_id: str) -> bool:
    """Whether this organisation's chat is the Chief of Staff (the server switch and Admin → Agents)."""
    try:
        from auto_ontology.harness import flags  # noqa: PLC0415
        from auto_ontology.harness.sidekick import settings  # noqa: PLC0415
        from auto_ontology.server.chat.sidekick_chat import runtime_on  # noqa: PLC0415

        return bool(runtime_on() and flags.harness_enabled() and settings.get(tenant_id, "sidekick.enabled"))
    except Exception:  # noqa: BLE001 — unknown: the ordinary starter questions
        return False


def _db(sql: str, args: tuple = (), one: bool = False):  # noqa: ANN202
    tenancy.ensure()
    with psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True) as c:
        c.execute("""CREATE TABLE IF NOT EXISTS suggestion_cache (
            key text PRIMARY KEY, tenant_id text NOT NULL, payload jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now())""")
        cur = c.execute(sql, args)
        return cur.fetchone() if one else None


def suggest(tenant: tenancy.Tenant, history: list[dict[str, Any]], count: int = 4) -> dict[str, Any]:
    history = [h for h in history if h.get("question")][-4:]
    cos = not history and _chief_of_staff_on(tenant.tenant_id)
    version = tenantdb.catalog_version(tenant.catalog_database)
    # keyed on the data too: the AI refresh writes the starter questions for new data before anyone asks (refresh.py)
    from . import refresh  # noqa: PLC0415

    data = refresh.current_stamp(tenant.tenant_id) if not history else None
    key = "s:" + hashlib.sha256(json.dumps([tenant.tenant_id, version, data, history, count] + (["cos"] if cos else []),
                                           sort_keys=True).encode()).hexdigest()[:32]
    row = _db("SELECT payload FROM suggestion_cache WHERE key=%s", (key,), one=True)
    if row and row[0].get("questions"):
        return {**row[0], "stored": True}
    llm = get_llm_client(max_tokens=1024)
    if history:
        convo = "\n\n".join(f"Q: {h['question']}\nA: {(h.get('answer') or '')[:1200]}" for h in history)
        ask = (f"The conversation so far:\n{convo}\n\nSuggest {count} follow-up questions that build on the last answer: "
               "drill into it, compare, explain a change, or chart it. Do not repeat a question already asked.")
        kind = "follow_up"
    elif cos:
        ask = COS_STARTERS.format(count=count)
        kind = "chief_of_staff"
    else:
        ask = f"Suggest {count} good first questions for a leader exploring this data."
        kind = "starter"
    system = SYSTEM.format(brief=tenant.domain_brief, schema=tenantdb.schema_text(tenant.catalog_database))
    if cos:
        system = system.replace("answerable from the tables below with one query", "about the tables below")
    from auto_ontology.server import ai_budget  # noqa: PLC0415

    with ai_budget.for_tenant(tenant.tenant_id, "suggestions"):
        out = invoke_with_structured_output(llm, [SystemMessage(content=system), HumanMessage(content=ask)], Suggestions)
    qs = [q.strip() for q in (out.questions if out else []) if q.strip()][:count]
    payload = {"questions": qs, "kind": kind}
    if qs:
        _db("INSERT INTO suggestion_cache (key, tenant_id, payload) VALUES (%s, %s, %s) ON CONFLICT (key) DO NOTHING",
            (key, tenant.tenant_id, json.dumps(payload)))
    return {**payload, "stored": False}
