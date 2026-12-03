"""What the person already named, so the Chief of Staff does not ask it again (Harness V3.1 H4, FF-H4-03).

The lead's instructions say: do not ask when everything that decides the answer is named. That was a prompt line only;
a model still asked "which period?" after "… for October 2026". Here it is a rule in code: ``ask_user`` refuses a
question about a period, an entity or a version the person's own words already name, and tells the lead what they
named, so it goes on with it. A question about something they did not name is asked as before.

Deterministic, English and Dutch, from the person's own words only (never the screen, which is untrusted).
"""

from __future__ import annotations

import re
from typing import Any

from auto_ontology.harness.sidekick.mode import _norm, period_of

_PERIOD = re.compile(
    r"\b(last month|this month|last closed month|previous month|year to date|year-to-date|ytd|quarter to date|qtd|"
    r"q[1-4]( 20\d\d)?|h[12]( 20\d\d)?|fy ?20\d\d|fy|full year|full-year|20\d\d|vorige maand|deze maand|"
    r"dit jaar tot nu|kwartaal|heel jaar)\b")
_VERSION = re.compile(
    r"\b(against|vs\.?|versus|compared (with|to)|tegenover|in)\s+(the\s+)?(budget|forecast|prior year|last year|"
    r"latest estimate|outlook|plan|begroting|prognose|vorig jaar)\b|\b(budget|latest estimate|released outlook|"
    r"approved forecast|prior year|begroting)\b")
_ENTITY_WORDS = re.compile(r"\b(group|the group|consolidated|all entities|every entity|by entity|per entity|"
                           r"each entity|groep|geconsolideerd|per entiteit)\b")

# what a question asks about
_ASKS: dict[str, re.Pattern[str]] = {
    "period": re.compile(r"\b(period|month|quarter|year|when|date|horizon|ytd|periode|maand|kwartaal|jaar|wanneer)\b"),
    "entity": re.compile(r"\b(entity|entities|business unit|segment|segments|company|scope|group or|by entity|"
                         r"entiteit|entiteiten|bedrijfsonderdeel|segment)\b"),
    "version": re.compile(r"\b(version|budget or|forecast or|compare(d)? (with|to|against)|comparison|against what|"
                          r"baseline|scenario|versie|vergelijk|tegenover wat)\b"),
}


def _entity_names(tenant_id: str) -> list[str]:
    try:
        from auto_ontology.server.fpa import data  # noqa: PLC0415

        ents = data.hierarchy(tenant_id).get("entities") or {}
    except Exception:  # noqa: BLE001 — without names only the generic words count
        return []
    names = [_norm(str(e.get("entity_name") or e.get("name") or "")) for e in ents.values()]
    shared = set.intersection(*(set(n.split()) for n in names)) if len(names) > 1 else set()
    out = []
    for n in names:
        own = " ".join(w for w in n.split() if w not in shared)
        if len(own) > 3:
            out.append(own)
    return out


def named(message: str, tenant_id: str) -> dict[str, str]:
    """What the person's words name: ``period``, ``entity`` and ``version``, each as the words they used."""
    t = _norm(message)
    out: dict[str, str] = {}
    if p := period_of(t):
        out["period"] = p
    elif m := _PERIOD.search(t):
        out["period"] = m.group(0)
    if m := _ENTITY_WORDS.search(t):
        out["entity"] = m.group(0)
    else:
        for n in _entity_names(tenant_id):
            if re.search(r"\b" + re.escape(n) + r"\b", t):
                out["entity"] = n
                break
    if m := _VERSION.search(t):
        out["version"] = m.group(0)
    return out


def asks_about(question: str) -> set[str]:
    """What a question asks: period, entity and/or version (empty: something else, e.g. a format or an owner)."""
    t = _norm(question)
    return {k for k, pat in _ASKS.items() if pat.search(t)}


def needless(question: str, message: str, tenant_id: str) -> dict[str, Any] | None:
    """Why *question* need not be asked: ``{"known": {...}, "left": [...]}`` when it asks about something the person
    named (``left``: what it asks that they did not name), else None."""
    asks = asks_about(question)
    if not asks:
        return None
    have = named(message, tenant_id)
    known = {k: v for k, v in have.items() if k in asks}
    if not known:
        return None
    return {"known": known, "left": sorted(asks - set(known))}
