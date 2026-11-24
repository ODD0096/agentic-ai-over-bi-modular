"""Chat answers to "what is <measure>?" from the organisation's own definitions (browser test of 6fb2f3be, P2).

Two sources, both the organisation's own and both already shown in the app:

* the metric registry (spec 1.2): every registered metric's definition in force — the same one the dashboards compile
  and the verification gate checks against — with its version, owner, the warehouse table it reads and its
  synonyms; the organisation's own metric glossary (``glossary_sql``) only for the metrics the registry does not
  define (the dashboards pack merges the two, ``packs.dashboards.pack_meta``), and
* the headline cards of its dashboards: each card's label and its "how" line (for example *Well uptime — hours on ÷
  24 h per well-day*), read from the card's own query text.

Only questions that ask what something is or how it is calculated are answered here, and only when a defined measure
is named. No figures are read: a definition says how a figure is made, not its value (that is a data question).
"""

from __future__ import annotations

import logging
import re
import time
import unicodedata
from typing import Any

from auto_ontology.server.chat import outcome
from auto_ontology.server.chat.outcome import ToolOutcome

logger = logging.getLogger(__name__)

_ASKS = re.compile(
    r"(?<![a-z0-9])(?:what (?:is|are|does|do)|what's|define|definition|meaning|mean|explain|how (?:is|are|do you|do we) "
    r"(?:\w+ ){0,3}(?:calculated|computed|measured|defined|worked out)|wat (?:is|zijn|betekent|betekenen)|definitie|"
    r"betekenis|hoe (?:wordt|worden|bereken)\w*|leg uit)(?![a-z0-9])"
)
_STOP = set("the a an of our is are what how does do we you mean meaning define definition explain calculated "
            "computed measured defined de het een van onze ons wat is zijn hoe wordt worden berekend betekent "
            "definitie leg uit per in for and".split())  # fmt: skip
_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
TTL_S = 300

TEXT = {
    "en": {
        "intro": "How {org} defines it (from its own definitions; no figures):",
        "glossary": "Metric glossary",
        "registry": "Metric registry",
        "reads": "reads",
        "card": "Dashboard {dash}, headline card",
        "owner": "owner",
        "version": "version",
        "unit": "unit",
        "grain": "grain",
        "formula": "formula",
        "outro": "Ask for the figure itself (for example with a period) and it is read from the data.",
    },
    "nl": {
        "intro": "Zo definieert {org} het (uit de eigen definities; geen cijfers):",
        "glossary": "Metriekenlijst",
        "registry": "Metriekenregister",
        "reads": "leest",
        "card": "Dashboard {dash}, kerncijferkaart",
        "owner": "eigenaar",
        "version": "versie",
        "unit": "eenheid",
        "grain": "korrel",
        "formula": "formule",
        "outro": "Vraag naar het cijfer zelf (bijvoorbeeld met een periode) en het wordt uit de data gelezen.",
    },
}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    return " ".join(
        re.findall(
            r"[a-z0-9]+",
            "".join(c for c in s if not unicodedata.combining(c)).casefold(),
        )
    )


# a headline card in a dashboard query: SELECT '<label>' AS label, ... , '<how>' [AS how] FROM / UNION ALL SELECT ...
_SEGMENT = re.compile(r"SELECT\s+'([^']+)'(.*?)(?=UNION ALL|$)", re.S | re.I)
_LITERAL = re.compile(r"'([^']*)'")


def card_definitions(pack: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for dash in pack.get("dashboards") or []:
        for tile in dash.get("tiles") or []:
            if tile.get("type") != "kpis" or not tile.get("sql"):
                continue
            for label, rest in _SEGMENT.findall(tile["sql"]):
                lits = [
                    x for x in _LITERAL.findall(rest) if x and not x.startswith(":")
                ]
                how = lits[-1] if lits else ""
                if how and len(how) > 6 and " " in how:
                    out.append(
                        {
                            "kind": "card",
                            "name": label,
                            "how": how,
                            "dashboard": dash.get("title") or dash["id"],
                        }
                    )
    return out


def entries(tenant: Any) -> list[dict[str, Any]]:
    key = getattr(tenant, "tenant_id", "")
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < TTL_S:
        return hit[1]
    from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415

    pack = D.pack_for(tenant)
    out: list[dict[str, Any]] = []
    try:
        for g in D.pack_meta(tenant, pack).get("glossary") or []:
            if g.get("metric_name"):
                out.append({"kind": "glossary", "name": g["metric_name"], **g})
    except Exception:  # noqa: BLE001
        logger.warning("metric glossary unreadable", exc_info=True)
    out += card_definitions(pack)
    _CACHE[key] = (time.time(), out)
    return out


def match(
    question: str, items: list[dict[str, Any]], limit: int = 3
) -> list[dict[str, Any]]:
    """Entries whose name is named in the question (every word of the name, at least one 4+ letters)."""
    q = set(_norm(question).split())
    scored = []
    for e in items:
        best = 0
        for name in (e["name"], *(e.get("synonyms") or ())):
            words = [w for w in _norm(name).split() if w not in _STOP]
            # whole words only (singular or plural): "difference" never names "Differential"; a short name such as
            # ECL or LTIF counts when it is the whole name
            if (
                words
                and (any(len(w) >= 4 for w in words) or (len(words) == 1 and len(words[0]) >= 2))
                and all(w in q or f"{w}s" in q or w.rstrip("s") in q for w in words)
            ):
                best = max(best, len(words))
        if best:
            scored.append((best, e["kind"] == "glossary", e))
    scored.sort(key=lambda x: (-x[0], not x[1]))
    seen, out = set(), []
    for _, _, e in scored:
        k = (_norm(e["name"]), e["kind"], e.get("how"))
        if k not in seen:
            seen.add(k)
            out.append(e)
    return out[:limit]


def _lang(message: str) -> str:
    try:
        from auto_ontology.harness.rag.search import is_dutch  # noqa: PLC0415

        return "nl" if is_dutch(message) else "en"
    except Exception:  # noqa: BLE001
        return "en"


def format_answer(org: str, found: list[dict[str, Any]], lang: str) -> str:
    t = TEXT[lang if lang in TEXT else "en"]
    lines = [t["intro"].format(org=org), ""]
    for e in found:
        if e["kind"] == "glossary":
            formula = e.get("numerator") or ""
            if e.get("denominator"):
                formula = f"({formula}) ÷ ({e['denominator']})"
            meta = [f"{t['version']} {e.get('version')}" if e.get("version") else "", e.get("status") or "",
                    f"{t['owner']} {e['owner']}" if e.get("owner") else ""]  # fmt: skip
            lines.append(
                f"*{e['name']}* — {t['registry'] if e.get('registry') else t['glossary']} "
                f"({', '.join(m for m in meta if m)})"
            )
            if formula:
                lines.append(f"{t['formula']}: {formula}")
            if e.get("source_tables"):
                lines.append(f"{t['reads']}: {', '.join(e['source_tables'])}")
            extra = [
                f"{t['unit']}: {e['unit']}" if e.get("unit") else "",
                f"{t['grain']}: {e['grain']}" if e.get("grain") else "",
            ]
            if any(extra):
                lines.append(" · ".join(x for x in extra if x))
            if e.get("notes"):
                lines.append(str(e["notes"]))
        else:
            lines.append(f"*{e['name']}* — {t['card'].format(dash=e['dashboard'])}")
            lines.append(str(e["how"]))
        lines.append("")
    lines.append(t["outro"])
    return "\n".join(lines)


def definition_answer(user_id: str | None, message: str) -> ToolOutcome:
    """The definitions answer for "what is <a defined measure>?", as a typed outcome (spec 2.1).

    Its Admin → Tools switch (``ontology.search``) holds in Auto too: switched off, it does not run.
    """
    if not user_id:
        return outcome.off("no signed-in person")
    if not _ASKS.search(" " + _norm(message) + " "):
        return outcome.off("not a question about what a measure means")
    try:
        from auto_ontology.server import tenancy  # noqa: PLC0415

        tenant = tenancy.for_user(user_id)
        if tenant is None:
            return outcome.off("no organisation for this person")
        from auto_ontology.harness.runtime import org_allows  # noqa: PLC0415

        if not org_allows(tenant.tenant_id, "ontology.search"):
            return outcome.switched_off()
        found = match(message, entries(tenant))
    except Exception as exc:  # noqa: BLE001 — the chat answers another way and says the tool failed
        logger.warning("definitions unreadable", exc_info=True)
        return outcome.failed(type(exc).__name__)
    if not found:
        return outcome.declined()
    return outcome.found(format_answer(tenant.display_name, found, _lang(message)))
