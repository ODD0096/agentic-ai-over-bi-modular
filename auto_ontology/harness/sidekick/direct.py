"""The answers the Chief of Staff gives without a model (Harness V3.1 H3, FF-H3-01; ``mode.py`` decides when).

``DIRECT``: the certified Company Brain facts the question names — one metric, an entity, a month or the months there
are — read through the gateway (``brain.read``, the person's own access) and written out as a table: value, state,
version, approver and the ``[brain:<id>]`` reference. A fact that is not certified shows its state and no value (B-05).
When no fact matches one metric unambiguously, nothing is answered here and the question goes to the agent.

``WORKFLOW``: where the person starts or decides the process, and that the Chief of Staff starts nothing.

``AI_FUNCTION`` (FF-H3-02): the one model call of this module — a draft commentary on one certified variance by the
Variance & Commentary Agent, with no tools, recorded as its run; a draft naming a figure the fact does not hold is not
shown.
"""

from __future__ import annotations

import re
from typing import Any

from auto_ontology.harness.sidekick.mode import Resolution, _norm

MAX_ROWS = 24

_STATE = {
    "CERTIFIED": ("Certified", "Gecertificeerd"),
    "STALE": ("Not current", "Niet actueel"),
    "PROJECTION_PENDING": ("Certification pending", "Certificering loopt"),
    "CONFLICT": ("Conflict", "Conflict"),
}
_KIND = {
    "approved_forecast": ("approved forecast", "goedgekeurde forecast"),
    "released_outlook": ("released outlook", "vrijgegeven outlook"),
    "variance_case": ("accepted variance", "geaccepteerde afwijking"),
}
_ENTITY_WORDS = {"group": "group", "groep": "group", "total": "group", "totaal": "group"}


def _label(metric_id: str) -> str:
    """The metric's name as a person writes it: "forecast:Group EBITDA" → "group ebitda", "pl:ebitda" → "ebitda"."""
    return _norm(metric_id.split(":", 1)[-1].replace("_", " "))


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9&%/]+", text))


def _entities(tenant_id: str, facts: list[dict[str, Any]]) -> dict[str, str]:
    """word → entity id, for the entities the facts carry: their id, and the words of their name that set them apart
    ("Corvane Upstream" → "upstream")."""
    ids = {f["entity_id"] for f in facts}
    out = {i: i for i in ids} | {w: e for w, e in _ENTITY_WORDS.items() if e in ids}
    names: dict[str, str] = {}
    try:
        from auto_ontology.server.fpa import data  # noqa: PLC0415

        # every entity of the organisation: one the person names that has no fact here must not read as another
        for eid, e in (data.hierarchy(tenant_id).get("entities") or {}).items():
            names[eid] = str(e.get("entity_name") or e.get("name") or "")
    except Exception:  # noqa: BLE001 — without names an entity is still found by its id
        names = {}
    for f in facts:  # a variance names its entity itself
        if (n := (f.get("content") or {}).get("entity_name")) and f["entity_id"] not in names:
            names[f["entity_id"]] = str(n)
    shared = set.intersection(*(_words(_norm(n)) for n in names.values())) if len(names) > 1 else set()
    for eid, n in names.items():
        for w in _words(_norm(n)) - shared:
            if len(w) > 3:
                out.setdefault(w, eid)
    return out


def _pick(facts: list[dict[str, Any]], message: str, tenant_id: str) -> list[dict[str, Any]]:
    """The facts of the one metric (and entity) the message names, or [] when it names none or several."""
    t = _norm(message)
    words = _words(t)
    labels = {_label(f["metric_id"]) for f in facts}
    named = [lb for lb in labels if _words(lb) <= words and re.search(r"\b" + re.escape(lb) + r"\b", t)]
    if not named:
        return []
    longest = max(len(lb) for lb in named)
    named = [lb for lb in named if len(lb) == longest]
    if len(named) != 1:
        return []
    got = [f for f in facts if _label(f["metric_id"]) == named[0]]
    ents = {f["entity_id"] for f in got}
    lookup = _entities(tenant_id, got)
    asked = {lookup[w] for w in words if w in lookup}
    if len(asked) > 1:
        return []
    if asked:  # the entity named, or nothing when it has no fact of this metric
        got = [f for f in got if f["entity_id"] in asked]
    elif len(ents) > 1:
        if "group" not in ents:
            return []
        got = [f for f in got if f["entity_id"] == "group"]
    return sorted(got, key=lambda f: f["period"])


def _name(uid: str | None) -> str | None:
    if not uid:
        return None
    try:
        from auto_ontology.server.brain import consistency  # noqa: PLC0415

        return consistency._name(uid) or uid  # noqa: SLF001 — the approver's name, as WS4 and WS5 show it
    except Exception:  # noqa: BLE001
        return uid


def _num(v: float) -> str:
    return f"{v:,.1f}" if abs(v) >= 10_000 else f"{v:,.2f}"  # as precise as the Brain holds a finance figure


def _value(f: dict[str, Any]) -> str:
    v = f.get("certified_value")
    if v is None:
        return "—"
    unit = f.get("unit") or ""
    if unit == "USD" and abs(v) >= 1e6:  # the released outlook is held in USD; finance reads it in millions
        return f"{_num(v / 1e6)} USD m"
    return f"{_num(float(v))} {unit}".strip()


def certified_answer(kit: Any, res: Resolution, message: str, lang: str, tenant_id: str) -> str | None:
    """The DIRECT answer, or None when the Brain holds no certified fact this question names unambiguously."""
    nl = lang == "nl"
    args = dict(res.read)
    args["limit"] = 200
    kit.call("brain.read", args)
    if not kit.results or not isinstance(kit.results[-1], dict):
        return None
    facts = list(kit.results[-1].get("facts") or [])
    rows = _pick(facts, message, tenant_id)
    if not rows or len(rows) > MAX_ROWS:
        return None
    kind = _KIND.get(args["kind"], (args["kind"], args["kind"]))[1 if nl else 0]
    first = rows[0]
    entity = (first.get("content") or {}).get("entity_name") or first["entity_id"]
    metric = first["metric_id"].split(":", 1)[-1].replace("_", " ")
    head = (f"*{metric[:1].upper()}{metric[1:]}, {entity}: {kind}*" if entity != "total:all"
            else f"*{metric[:1].upper()}{metric[1:]}: {kind}*")
    # one line per month, in the chat's own format (formatMessageContent: *bold*, <url|label>; no Markdown tables)
    table = []
    for f in rows:
        state = _STATE.get(f.get("certification") or "", (f.get("certification"), f.get("certification")))
        table.append(f"{f['period']}: *{_value(f)}* · {state[1 if nl else 0]} · [brain:{f['business_object_id']}]")
    versions = {f.get("source_version") for f in rows}
    approvers = {(f.get("content") or {}).get("approved_by_name") or _name(f.get("approved_by")) for f in rows} - {None}
    lines = [head, *table, ""]
    ver = ", ".join(sorted(str(v)[:12] for v in versions if v))
    if nl:
        lines.append(f"Versie {ver}" + (f" · goedgekeurd door {', '.join(sorted(approvers))}" if approvers else "") + ".")
    else:
        lines.append(f"Version {ver}" + (f" · approved by {', '.join(sorted(approvers))}" if approvers else "") + ".")
    off = [f for f in rows if f.get("certification") != "CERTIFIED"]
    for f in off[:3]:
        lines.append(f"{f['period']}: {f.get('state_message') or ''}".strip())
    lines.append("")
    lines.append("Direct uit de gecertificeerde feiten van de Company Brain gelezen; er is geen agent gestart."
                 if nl else "Read directly from the Company Brain's certified facts; no agent was started.")
    return "\n".join(lines)


def workflow_answer(res: Resolution, lang: str) -> str:
    """The WORKFLOW answer: where the person does it, and that nothing was started or decided here."""
    w = res.workflow
    if w.get("action") == "decide":
        return ("Goedkeuren, vrijgeven en publiceren gebeurt in </work|Work> door de persoon met die rol, met een "
                "reden; de Chief of Staff keurt niets goed en publiceert niets. Ik kan uitleggen wat er ter "
                "goedkeuring ligt." if lang == "nl" else
                "Approving, releasing and publishing is done in </work|Work> by the person who holds that role, with a "
                "reason; the Chief of Staff approves and publishes nothing. I can explain what is waiting for "
                "approval.")
    return (f"{w['name']} start je in de Workspace: <{w['href']}|open de wizard>. Daar kies je het jaar, de entiteiten "
            "en de eigenaren, en zie je de controles vóór het starten. De Chief of Staff start geen proces vanuit de "
            "chat." if lang == "nl" else
            f"{w['name']} is started in its Workspace: <{w['href']}|open the wizard>. There you choose the year, the "
            "entities and the owners, and see the checks before it starts. The Chief of Staff does not start a "
            "process from chat.")


# ---------------------------------------------------------------------------------------------------- AI_FUNCTION

COMMENTARY_AGENT = "variance_commentary"  # the team's Variance & Commentary Agent (registry: cos.variance_commentary)

COMMENTARY = """You draft variance commentary for {org}'s finance team. Write the commentary for the ONE certified
variance below, for the CFO pack, in {language}: three to five plain sentences — the gap and whether it is favourable
or unfavourable for this line, what explains it, and what to watch next.

{skills}Rules (they come before any skill):
- Use only the figures in the fact below (unit USD m), rounded to one decimal at most. No other figure, no estimate,
  no percentage you work out yourself. The amounts are effects on profit, so a cost is negative: write a cost or an
  overspend as the positive amount it is ("actual cost 507.1 USD m, 53.2 USD m over budget"), never "USD -507.07 m".
- Explain only with the reasons, the owner's answer and the accepted commentary given below. If they give no reason,
  say the cause is not recorded yet; never invent one.
- No heading, no list, no table, no source line: only the commentary sentences.

The certified variance (Company Brain):
{fact}"""


def _commentary_fact(f: dict[str, Any]) -> dict[str, Any]:
    c = f.get("content") or {}
    keep = ("line", "entity_name", "comparison_name", "actual", "budget", "reasons", "owner_answer", "commentary",
            "why_material")
    return {"period": f["period"], "unit": f.get("unit"), "variance": f.get("certified_value"),
            **{k: c[k] for k in keep if c.get(k) not in (None, "", [])}}


def commentary_answer(kit: Any, res: Resolution, message: str, lang: str, tenant_id: str, org: str,
                      model: Any) -> str | None:
    """The AI_FUNCTION answer: a draft commentary on the one certified variance the message names, written by the
    Variance & Commentary Agent in one call with no tools, its figures checked in code. None when no single certified
    variance matches (the agent takes the question)."""
    import json  # noqa: PLC0415

    from auto_ontology.harness.sidekick import figure_check  # noqa: PLC0415

    nl = lang == "nl"
    kit.call("brain.read", {**res.read, "limit": 200})
    if not kit.results or not isinstance(kit.results[-1], dict):
        return None
    rows = _pick(list(kit.results[-1].get("facts") or []), message, tenant_id)
    if len(rows) != 1 or rows[0].get("certification") != "CERTIFIED":
        return None  # several, none, or not certified: an investigation says which and why
    f = rows[0]
    fact = _commentary_fact(f)
    step, t0 = kit.steps.start(f"ai_function.{COMMENTARY_AGENT}")
    # the agent's own skills as its organisation set them, only those this task needs, pinned (skills.py, FF-H3-03)
    from auto_ontology.harness.sidekick import skills as sk_skills  # noqa: PLC0415
    from auto_ontology.harness.sidekick import team  # noqa: PLC0415

    candidates = team.effective(team.BY_ID[COMMENTARY_AGENT], kit.settings).skills
    chosen = sk_skills.select(candidates, f"variance commentary\n{message}")
    kit.skills_used = [c.pinned for c in chosen]
    prompt = COMMENTARY.format(org=org, language="Dutch" if nl else "English", fact=json.dumps(fact, indent=1),
                               skills=sk_skills.prompt(chosen))
    try:
        out = model.invoke([{"role": "user", "content": prompt}])
        draft = str(getattr(out, "content", out) or "").strip()
    except Exception as exc:  # noqa: BLE001 — reported to the person as a failed step, never as a draft
        kit.steps.end(step, t0, "failed", f"The agent did not answer: {type(exc).__name__}")
        _record_commentary(kit, prompt, "", t0, failed=True)
        return ("De Variance & Commentary Agent gaf geen antwoord; er is geen concept." if nl
                else "The Variance & Commentary Agent did not answer; there is no draft.")
    _record_commentary(kit, prompt, draft, t0, failed=False)
    kit.results.append(_accepted_figures(f))  # evidence for this check and for the answer's own check after it
    checked = figure_check.check(draft, kit.results, message)
    missing = (checked or {}).get("not_found") or []
    kit.steps.end(step, t0, "done" if not missing else "failed",
                  "figures checked against the certified variance" + (f"; not in it: {', '.join(missing)}"
                                                                      if missing else ""))
    c = f.get("content") or {}
    title = f"*{'Conceptcommentaar' if nl else 'Draft commentary'}: {c.get('line') or f['metric_id']}, " \
            f"{c.get('entity_name') or f['entity_id']}, {f['period']}*"
    figures = (f"{'Werkelijk' if nl else 'Actual'} {_value({**f, 'certified_value': c.get('actual')})} · "
               f"{'Budget'} {_value({**f, 'certified_value': c.get('budget')})} · "
               f"{'Afwijking' if nl else 'Variance'} *{_value(f)}* · [brain:{f['business_object_id']}]")
    where = "</dashboards/fpa-performance|WS4 Variance worklist>"
    if missing:  # fail closed: a draft that names a figure the fact does not hold is not shown
        body = (f"Het concept noemde cijfers die niet in de gecertificeerde afwijking staan ({', '.join(missing)}); "
                "het wordt daarom niet getoond." if nl else
                f"The draft named figures that are not in the certified variance ({', '.join(missing)}), so it is "
                "not shown.")
    else:
        body = draft
    tail = (f"Alleen een concept, niets is opgeslagen: de eigenaar van de case legt het commentaar vast in de {where}."
            if nl else f"A draft only, nothing is saved: the case owner records commentary in the {where}.")
    return "\n".join([title, body, "", figures, tail])


def _accepted_figures(f: dict[str, Any]) -> dict[str, Any]:
    """The fact's actual and budget in its unit, and the figures written in its accepted texts (the accepted
    commentary, why it is material, the owner's answer): what a draft may repeat, as evidence for its figure check."""
    from auto_ontology.server import grounding  # noqa: PLC0415

    c = f.get("content") or {}
    # the actual and the budget sit in the fact's content without a unit: they are in the fact's unit
    rows = [{"value": c[k], "unit": f.get("unit") or ""} for k in ("actual", "budget")
            if isinstance(c.get(k), (int, float))]
    for key in ("commentary", "why_material", "owner_answer"):
        for g in grounding.parse(str(c.get(key) or "")).figures:
            # an amount written without a unit ("Field B 21.3") is in the fact's unit, and may be quoted with it
            rows.append({"value": g.value, "unit": g.unit or f.get("unit") or ""})
            if not g.unit:
                rows.append({"value": g.value})
    return {"accepted_text_figures": rows}


def _record_commentary(kit: Any, prompt: str, draft: str, t0: float, *, failed: bool) -> None:
    """The call as a run of the Variance & Commentary Agent (Admin → Agents), as a team run is recorded."""
    import time  # noqa: PLC0415

    try:
        from auto_ontology.harness.sidekick import runtime  # noqa: PLC0415
        from auto_ontology.server import agents_registry as reg  # noqa: PLC0415

        reg.record(kit.turn.tenant_id, "chief_of_staff",
                   reg.RunCtx(agent=f"cos.{COMMENTARY_AGENT}", subject_type="chief_of_staff_run",
                              subject_id=kit.run_id, actor=kit.turn.user_id),
                   model=runtime.recorded_model(COMMENTARY_AGENT, kit.settings), input_tokens=len(prompt) // 4,
                   output_tokens=len(draft) // 4, estimated=True, failed=failed,
                   duration_ms=int((time.perf_counter() - t0) * 1000))
    except Exception:  # noqa: BLE001 — the registry must not stop an answer
        pass


# ------------------------------------------------------------------------- DIRECT: the plan and the variance result

_PLAN_LABEL = {"ebitda_fy": "EBITDA", "ebitda_margin_fy_pct": "EBITDA margin", "net_profit_fy": "Net profit",
               "revenue_fy": "Revenue", "closing_cash_end": "Closing cash", "min_closing_cash": "Lowest closing cash"}
_PLAN_STATUS = {"VERIFIED": ("Verified", "Geverifieerd"), "FAILED_CONTROL": ("Failed control", "Controle mislukt")}
_BRAIN_LABEL = {"CERTIFIED": ("Certified", "Gecertificeerd"), "STALE": ("Not current", "Niet actueel"),
                "PROJECTION_PENDING": ("Certification pending", "Certificering loopt"), "CONFLICT": ("Conflict", "Conflict"),
                "NOT_APPROVED": ("Not approved", "Niet goedgekeurd"), "UNAVAILABLE": ("Not confirmed", "Niet bevestigd")}


def _named_entity(message: str, tenant_id: str, names: dict[str, str]) -> str | None | bool:
    """The one entity (id) of *names* the message names; None when it names none; False when it names several."""
    words = _words(_norm(message))
    shared = set.intersection(*(_words(_norm(n)) for n in names.values())) if len(names) > 1 else set()
    hit = {eid for eid, n in names.items() for w in _words(_norm(n)) - shared if len(w) > 3 and w in words}
    return False if len(hit) > 1 else next(iter(hit), None)


def plan_answer(kit: Any, res: Resolution, message: str, lang: str, tenant_id: str) -> str | None:
    """A full-year KPI of the plan the dashboards show (``fpa.plan.read``, the person's FP&A scope): the figure, the
    plan, its status and input hash, and whether the Company Brain certifies it (B-05). None when it cannot be read
    for this person (the agent says why)."""
    nl = lang == "nl"
    names: dict[str, str] = {}
    try:
        from auto_ontology.server.fpa import data  # noqa: PLC0415

        names = {eid: str(e.get("entity_name") or e.get("name") or eid)
                 for eid, e in (data.hierarchy(tenant_id).get("entities") or {}).items()}
    except Exception:  # noqa: BLE001 — without names the group is read
        names = {}
    entity = _named_entity(message, tenant_id, names) if names else None
    if entity is False:
        return None
    args: dict[str, Any] = {"part": "kpis"} | ({"entity": entity} if entity else {})
    n0 = len(kit.results)
    kit.call("fpa.plan.read", args)
    if len(kit.results) == n0 or not isinstance(kit.results[-1], dict):
        return None  # refused or failed: the investigation explains it
    out = kit.results[-1]
    plan, kpis = out.get("plan") or {}, (out.get("result") or {}).get("kpis")
    if not plan.get("plan_id"):
        return None
    key = res.read["kpi"]
    label = _PLAN_LABEL.get(key, key)
    who = names.get(entity, entity) if entity else ("de groep" if nl else "the group")
    periods = plan.get("periods") or []
    span = f"{periods[0]} – {periods[-1]}" if periods else ""
    status = _PLAN_STATUS.get(plan.get("status") or "", (plan.get("status"), plan.get("status")))[1 if nl else 0]
    if kpis is None or kpis.get(key) is None:
        figure = ("geen cijfer: een controle van het plan is mislukt" if nl else
                  "no figure: a control of the plan failed") if plan.get("status") == "FAILED_CONTROL" else "—"
    else:
        v = float(kpis[key])
        if key.endswith("_pct"):
            figure = f"*{v:,.2f}%*"
            kit.results.append({"plan_kpi": {"value": v, "unit": "%"}})
        else:
            figure = f"*{_value({'certified_value': v, 'unit': 'USD'})}*"
            kit.results.append({"plan_kpi": {"value": v, "unit": "USD"}})  # its unit, for the figure check
    lines = [f"*{label}, {who}, {'planhorizon' if nl else 'plan horizon'} {span}:* {figure}",
             f"Plan {plan['plan_id']} — {plan.get('reason') or ''} · {status} · input {str(plan.get('input_hash'))[:12]}"]
    cert = plan.get("certification")
    if cert:
        state = _BRAIN_LABEL.get(cert.get("state") or "", (cert.get("state"), cert.get("state")))[1 if nl else 0]
        lines.append(f"Company Brain: {state} — {cert.get('message') or ''}".rstrip(" —"))
    elif entity:
        lines.append("Company Brain: alleen het groepsoutlook wordt gecertificeerd." if nl else
                     "Company Brain: only the group outlook is certified.")
    lines += ["", "Direct uit de planengine gelezen; er is geen agent gestart." if nl else
              "Read directly from the plan engine; no agent was started."]
    return "\n".join(lines)


_COMPARISON_LABEL = {"budget": ("budget", "budget"), "prior_year": ("prior year", "vorig jaar"),
                     "forecast": ("forecast", "forecast")}


def variance_answer(kit: Any, res: Resolution, message: str, lang: str) -> str | None:
    """The dashboard's variance result (``variance.read``: Performance & Variance, the person's access): the metric
    and entity the message names (EBITDA and every entity when it names none), against the comparison it names (all
    three when none), with each line's reference. Working figures, said to be: a variance is certified only once it is
    accepted in WS4. None when the result cannot be read or the message names no line it holds."""
    nl = lang == "nl"
    args = {"period": res.read["period"]} if res.read.get("period") else {}
    n0 = len(kit.results)
    kit.call("variance.read", args)
    if len(kit.results) == n0 or not isinstance(kit.results[-1], dict):
        return None
    r = kit.results[-1].get("result") or {}
    lines = list(r.get("entities") or [])
    if not lines:
        return None
    t = _norm(message)
    words = _words(t)
    metrics = sorted({ln["metric"] for ln in lines}, key=len, reverse=True)
    metric = next((m for m in metrics if re.search(r"\b" + re.escape(_norm(m)) + r"\b", t)), None)
    if metric is None and not re.search(r"\b(variance|variances|afwijking|afwijkingen|budget|forecast)\b", t):
        return None
    metric = metric or "EBITDA"
    labels = {ln["label"] for ln in lines}
    shared = set.intersection(*(_words(_norm(lb)) for lb in labels)) if len(labels) > 1 else set()
    asked = {lb for lb in labels for w in _words(_norm(lb)) - shared if len(w) > 3 and w in words}
    rows = [ln for ln in lines if ln["metric"] == metric and (not asked or ln["label"] in asked)]
    if not rows:
        return None
    want = res.read.get("comparison")
    period = r.get("period") or {}
    out = [f"*{'Afwijking' if nl else 'Variance'}, {metric}, {period.get('label') or ''} "
           f"({period.get('from')} – {period.get('to')})*"]
    for ln in rows:
        parts = []
        for v in ln.get("variances") or []:
            if want and v["comparison"] != want or v.get("variance") is None:
                continue
            kit.results.append({"variance_line": {"value": v["variance"], "unit": ln.get("unit") or ""}})
            word = _COMPARISON_LABEL.get(v["comparison"], (v["comparison"], v["comparison"]))[1 if nl else 0]
            amount = f"{v['variance']:+,.1f} {ln.get('unit') or ''}".strip()
            parts.append(f"vs {word} *{amount}*" if v["comparison"] == (want or "budget") else f"vs {word} {amount}")
        if parts:
            out.append(f"{ln['label']}: {', '.join(parts)} · [{ln['ref']}]")
    if len(out) == 1:
        return None
    versions = [f"{c['version']['name']} ({c['version']['status']})" for c in r.get("comparisons") or []
                if c.get("version") and (not want or c.get("key") == want)]
    out += ["", ("Vergeleken met " if nl else "Compared with ") + " and ".join(versions) + "." if versions else "",
            "Positief is gunstig." if nl else "Positive is favourable.",
            ("Werkcijfers van het Performance & Variance-dashboard, niet gecertificeerd: een afwijking wordt pas "
             "gecertificeerd als ze in WS4 is geaccepteerd. Direct gelezen; er is geen agent gestart.") if nl else
            ("Working figures of the Performance & Variance dashboard, not certified: a variance is certified once it "
             "is accepted in WS4. Read directly; no agent was started.")]
    return "\n".join(x for x in out if x is not None)


# ---------------------------------------------------------------------------- WORKFLOW: the person's own decisions

# the process a decision question names, as words an item's title carries (H4 FF-H4-02)
_PROCESS_WORDS: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"\b(latest estimate|le|outlook|reforecast|forecast|laatste schatting)\b"),
     ("latest estimate", "outlook", "forecast", "release", "ws5")),
    (re.compile(r"\b(budget|budgets|begroting)\b"), ("budget",)),
    (re.compile(r"\b(variance|variances|commentary|afwijking|toelichting)\b"), ("variance", "commentary", "ws4")),
    (re.compile(r"\b(target|targets|assumption|assumptions|doelen)\b"), ("target", "assumption")),
    (re.compile(r"\b(model|models|prediction|predictions)\b"), ("model", "prediction", "forecast")),
)


def decisions_answer(kit: Any, res: Resolution, message: str, lang: str) -> str | None:
    """The WORKFLOW answer to "approve / release / publish …": the decisions waiting for this person in Work (only
    those Work lets them decide), the ones the question names first, each with the link to decide it there. None when
    Work cannot be read (the plain pointer to Work is given instead)."""
    nl = lang == "nl"
    n0 = len(kit.results)
    kit.call("work.decisions.read", {})
    if len(kit.results) == n0 or not isinstance(kit.results[-1], dict):
        return None
    out = kit.results[-1]
    ds = list(out.get("decisions") or [])
    work = "</work|Work>"
    tail = ("Je beslist in Work, met je keuze en een reden; de Chief of Staff keurt niets goed." if nl else
            "You decide in Work, with your choice and a reason; the Chief of Staff approves nothing.")
    if not out.get("may_decide"):
        return ("Je hebt in Work geen rol die besluiten neemt: goedkeuren en vrijgeven doet de persoon met die rol, "
                f"in {work}." if nl else
                "You hold no role in Work that decides: approving and releasing is done by the person who holds that "
                f"role, in {work}.")
    if not ds:
        return (f"Er wacht nu niets op jouw besluit in {work}. " + tail if nl else
                f"Nothing is waiting for your decision in {work} right now. " + tail)
    t = _norm(message)
    words = next((ws for pat, ws in _PROCESS_WORDS if pat.search(t)), ())
    named = [d for d in ds if words and any(w in _norm(str(d.get("title") or "")) for w in words)]
    rest = [d for d in ds if d not in named]

    def line(d: dict[str, Any]) -> str:
        due = (f" · {'uiterlijk' if nl else 'due'} {d['due_at']}" if d.get("due_at") else "")
        kind = d.get("type") or ""
        return f"- {d['title']} · {kind}{due} · <{d['href']}|{'Open het besluit' if nl else 'Open the decision'}>"

    lines: list[str] = []
    if named:
        lines += [f"*{'Wacht op jouw besluit' if nl else 'Waiting for your decision'} ({len(named)})*",
                  *(line(d) for d in named)]
    elif words:
        lines.append("Er wacht geen besluit dat hierover gaat." if nl else
                     "No decision waiting for you is about this.")
    if rest:
        lines += [f"*{'Ook voor jou' if nl else 'Also waiting for you'} ({len(rest)})*" if named or words else
                  f"*{'Wacht op jouw besluit' if nl else 'Waiting for your decision'} ({len(rest)})*",
                  *(line(d) for d in rest[:5])]
    if out.get("total", len(ds)) > len(ds):
        lines.append(f"… {'en meer in' if nl else 'and more in'} {work}.")
    return "\n".join([*lines, "", tail])
