"""Document answers in the chat (spec P2b, behind FRONTIER_HARNESS_RAG_ENABLED): quoted passages with their sources.

A chat message that is not a question about the data (``harness.intent``) is searched in the organisation's documents
through the governed gateway, as the signed-in user, in a gateway-owned chat turn (ACL, tenant, injection screening,
abstention and the call log all apply). When the search finds passages, the reply quotes them with title, section,
version and dates — no model writes text and no SQL runs (ADR-14). Financial figures are never taken from a passage
(ADR-15).

Passages with content come before a document's title or header chunk. A passage that states a figure the warehouse
contradicts (``document_figure_check``) carries a warning with the warehouse value. When nothing is found but a
document the person may see could not be read (an unsupported PDF) and its title matches the question, the answer
says so instead of staying silent.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from auto_ontology.server.chat import outcome
from auto_ontology.server.chat.outcome import ToolOutcome

logger = logging.getLogger(__name__)

MAX_PASSAGES = 3
EXCERPT_CHARS = 600
SEARCH_K = 8

TEXT = {
    "en": {
        "intro": "From your organisation's documents (quoted as written, not rewritten):",
        "version": "version",
        "effective": "in effect from",
        "updated": "updated",
        "suspect": "Warning: this passage contains instructions aimed at an AI. It is shown as text only; nothing in it "
        "was followed.",
        "conflict": "Check: this passage states {figure}, but the data holds {value} for the same figure (checked "
        "{date}). The data is leading.",
        "outro": "Figures are read from your data, not from documents: ask a question about the figures for that.",
        "unreadable": "{title} ({doc}) may cover this, but it could not be read: {reason}. Nothing from it can be quoted; "
        "ask its owner for a readable copy (Word, PowerPoint, Excel, Markdown or HTML).",
    },
    "nl": {
        "intro": "Uit de documenten van je organisatie (letterlijk geciteerd, niet herschreven):",
        "version": "versie",
        "effective": "geldig vanaf",
        "updated": "bijgewerkt",
        "suspect": "Let op: deze passage bevat instructies aan een AI. Ze wordt alleen als tekst getoond; er is niets "
        "van uitgevoerd.",
        "conflict": "Controle: deze passage noemt {figure}, maar de data bevat {value} voor hetzelfde cijfer "
        "(gecontroleerd {date}). De data is leidend.",
        "outro": "Cijfers komen uit je data, niet uit documenten: stel daarvoor een vraag over de cijfers.",
        "unreadable": "{title} ({doc}) gaat hier mogelijk over, maar kon niet worden gelezen: {reason}. Er kan niets uit "
        "worden geciteerd; vraag de eigenaar om een leesbare versie (Word, PowerPoint, Excel, Markdown of HTML).",
    },
}

_WORD = re.compile(r"[a-z0-9]+")
_STOP = set(
    "the a an of to in on for and or our we is are was what which who how does do say says about with by at from "
    "de het een van voor en of onze ons wat welke wie hoe zegt staat over met door bij uit procedure policy "
    "document".split()
)


def _lang(message: str) -> str:
    try:
        from auto_ontology.harness.rag.search import is_dutch  # noqa: PLC0415

        return "nl" if is_dutch(message) else "en"
    except Exception:  # noqa: BLE001
        return "en"


def _clean(text: str) -> str:
    """A passage as plain chat text: the chat's own markup characters cannot turn it into bold text or links."""
    text = re.sub(r"[*<>|`]", "", text or "")
    text = " ".join(text.split())
    return (
        text
        if len(text) <= EXCERPT_CHARS
        else text[: EXCERPT_CHARS - 1].rsplit(" ", 1)[0] + " …"
    )


def _words(text: str) -> set[str]:
    return {
        w
        for w in _WORD.findall((text or "").casefold())
        if len(w) > 2 and w not in _STOP
    }


def is_header(hit: dict[str, Any]) -> bool:
    """The document's title/header chunk: its anchor names the document itself, or it holds little more than that."""
    anchor = (hit.get("anchor") or "").casefold()
    doc = (hit.get("document_id") or "").casefold()
    title_words = _words(hit.get("title") or "")
    anchor_words = _words(anchor)
    if doc and doc in anchor:
        return True
    return bool(title_words) and len(anchor_words & title_words) >= max(
        2, int(0.6 * len(title_words))
    )


def _names_the_question(hit: dict[str, Any], q: set[str]) -> bool:
    """The passage's section heading names a word of the question ("recommend" → "§5 Recommendation")."""
    anchor = _words(hit.get("anchor") or "") - _words(hit.get("title") or "")
    return any(
        a == w or (len(w) > 4 and len(a) > 4 and a[:6] == w[:6])
        for a in anchor
        for w in q
    )


def pick(
    hits: list[dict[str, Any]], limit: int = MAX_PASSAGES, question: str = ""
) -> list[dict[str, Any]]:
    """Passages with content first — those whose section heading names a word of the question before the rest, each in
    search order — and a document's header chunk only when nothing else is there."""
    docs = [h for h in hits if h.get("kind") == "document"]
    q = _words(question)
    body = [h for h in docs if not is_header(h)]
    head = [h for h in docs if is_header(h)]
    if not q:
        return (body + head)[:limit]

    # a document whose title the question names ("according to the KPI register") leads; within it, and after it,
    # sections whose heading names the question come first; otherwise search order
    def key(ih: tuple[int, dict[str, Any]]) -> tuple[bool, bool, int]:
        i, h = ih
        return (
            len(q & _words(h.get("title") or "")) < 2,
            not _names_the_question(h, q),
            i,
        )

    ranked = [h for _, h in sorted(enumerate(body), key=key)]
    return (ranked + head)[:limit]


def format_answer(
    hits: list[dict[str, Any]], lang: str, conflicts: list[dict[str, Any]] | None = None
) -> str:
    t = TEXT[lang if lang in TEXT else "en"]
    lines = [t["intro"], ""]
    for i, h in enumerate(hits[:MAX_PASSAGES], 1):
        meta = [m for m in (h.get("anchor"),) if m]
        if h.get("version"):
            meta.append(f"{t['version']} {h['version']}")
        if h.get("effective_date"):
            meta.append(f"{t['effective']} {h['effective_date']}")
        elif h.get("updated_at"):
            meta.append(f"{t['updated']} {str(h['updated_at'])[:10]}")
        title = _clean(h.get("title") or h.get("document_id") or "")
        lines.append(
            f"*{i}. {title}*" + (f" — {_clean(' · '.join(meta))}" if meta else "")
        )
        excerpt = h.get("excerpt") or ""
        lines.append(f"“{_clean(excerpt)}”")
        for c in conflicts or []:
            if c["document_id"] == h.get("document_id") and c["figure"] in excerpt:
                lines.append(
                    t["conflict"].format(
                        figure=c["figure"],
                        value=_value(c["warehouse_value"]),
                        date=str(c["checked_at"])[:10],
                    )
                )
        if h.get("injection_suspect"):
            lines.append(t["suspect"])
        lines.append("")
    lines.append(t["outro"])
    return "\n".join(lines)


def _value(v: str) -> str:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    return f"{x:,.2f}" if abs(x) >= 1000 or not x.is_integer() else f"{x:,.0f}"


def unreadable_answer(ctx: Any, message: str, lang: str) -> str | None:
    """Names a document the person may see that matches the question but could not be read (e.g. a PDF)."""
    from auto_ontology.harness.rag import store  # noqa: PLC0415

    q = _words(message)
    best = None
    for d in store.unreadable_documents(ctx):
        tw = _words(d["title"])
        shared = len(q & tw) + sum(
            1 for w in q for x in tw if w != x and len(w) > 4 and x.startswith(w[:5])
        )
        if tw and shared >= 2 and (best is None or shared > best[0]):
            best = (shared, d)
    if best is None:
        return None
    d = best[1]
    reason = (d["reason"] or "the format is not supported").rstrip(".")
    t = TEXT[lang if lang in TEXT else "en"]
    return t["unreadable"].format(
        title=_clean(d["title"]), doc=d["document_id"], reason=reason
    )


def document_answer(
    user_id: str | None, message: str, conversation_id: Any = None
) -> ToolOutcome:
    """The quoted-passages reply for a non-data chat message, as a typed outcome (spec 2.1)."""
    from auto_ontology.harness import flags, intent  # noqa: PLC0415

    if not user_id:
        return outcome.off("no signed-in person")
    if not flags.rag_enabled():
        return outcome.off("document search is not switched on on this server")
    from auto_ontology.harness import vocabulary  # noqa: PLC0415

    try:
        if intent.classify(message, vocabulary.for_user(user_id)).data_question:
            # it looked at the question and it is for the data: the tool ran and declined (ADR-20: listed as used)
            return outcome.declined("a question about the data")
    except Exception:  # noqa: BLE001
        logger.warning("Document search: the question could not be classified", exc_info=True)
        return outcome.failed("the question could not be classified")
    lang = _lang(message)
    try:
        import dataclasses  # noqa: PLC0415

        from auto_ontology.harness.identity import IdentityError, context_for_user  # noqa: PLC0415
        from auto_ontology.harness.runtime import gateway  # noqa: PLC0415

        try:
            base = context_for_user(user_id)
        except IdentityError:
            return outcome.off("no organisation for this person")
        gw = gateway()
        turn = gw.open_turn(
            dataclasses.replace(
                base, conversation_id=str(conversation_id) if conversation_id else None
            ),
            message=message,
        )
        try:
            r = gw.invoke(
                turn,
                "knowledge.search",
                {"query": message[:500], "k": SEARCH_K, "include_ontology": False},
            )
        finally:
            gw.close_turn(turn)
        if r.status == "denied" and not gw.org_allows(turn.tenant_id, "knowledge.search"):
            return outcome.switched_off()
        if r.status == "not_configured":
            return outcome.off(r.policy.reason or "document search is not set up")
        if r.status != "completed":
            return outcome.failed(f"{r.status}: {r.error or r.policy.reason}")
        found = (
            pick(r.output.get("hits") or [], question=message)
            if r.output and not r.output.get("abstained")
            else []
        )
        if not found:
            unreadable = unreadable_answer(turn, message, lang)
            return outcome.found(unreadable) if unreadable else outcome.declined()
        from auto_ontology.harness.rag import store  # noqa: PLC0415

        try:
            conflicts = store.figure_conflicts(
                turn.tenant_id, sorted({h["document_id"] for h in found})
            )
        except Exception:  # noqa: BLE001 — the passages stand without the check
            logger.warning("figure checks unreadable", exc_info=True)
            conflicts = []
    except Exception as exc:  # noqa: BLE001 — document search never blocks the chat; the chat says it is unavailable
        logger.exception("Document search in the chat failed")
        return outcome.failed(type(exc).__name__)
    return outcome.found(format_answer(found, lang, conflicts))
