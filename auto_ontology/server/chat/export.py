"""Chat exports: "export this as PDF / Word / PowerPoint" gives the person the file.

A chat message that asks for an export (:func:`export_format`) is not a question about the data: no model runs and no
SQL is written (ADR-14). The reply is a download link; the file holds the conversation's answered turns exactly as
they were stored — the question, the answer text, the result table and each chart's own data (PowerPoint also draws
the chart) — nothing is recomputed or rewritten. The reply and the file's labels follow the language of the request.
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any, Literal

import psycopg
from psycopg.rows import dict_row

from auto_ontology.server.chat.export_render import Block, Table, render
from auto_ontology.server.chat.conversation_dal import ConversationAccessError

Format = Literal["pdf", "docx", "pptx"]

MEDIA: dict[str, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}
LABEL = {"pdf": "PDF", "docx": "Word", "pptx": "PowerPoint"}

_FORMATS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("pdf", re.compile(r"\bpdf\b")),
    (
        "docx",
        re.compile(r"\b(docx?|word(?:[- ]?(?:document|doc|bestand|file))?|ms word)\b"),
    ),
    (
        "pptx",
        re.compile(
            r"\b(pptx?|power ?point|slides?|slide ?deck|deck|presentati(?:e|on))\b"
        ),
    ),
)
# an export verb, or "as / als / in / to / naar (a|een) <format>"
_ASK = re.compile(
    r"\b(export\w*|exporteer\w*|download\w*|save|opslaan|sla\b.*\bop|bewaar\w*|geef\b.*\b(?:als|in)|give\b.*\b(?:as|in)"
    r"|maak\b.*\b(?:een|als|in)|make\b.*\b(?:a|as|into)|turn\b.*\binto|zet\b.*\b(?:in|om))\b"
    r"|\b(?:as|als|in|to|naar|into)\s+(?:a\s+|an\s+|een\s+)?(?:pdf|word|docx?|pptx?|power ?point|slides?|deck)\b"
)
MAX_ROWS = 1000
MAX_COLS = 12
MAX_TURNS = 30

_NL_MARKERS = {
    "exporteer", "exporteren", "gesprek", "als", "naar", "geef", "maak", "dit", "deze", "graag", "bestand",
    "een", "van", "kun", "kunt", "je", "het", "presentatie", "opslaan", "bewaar", "mij", "me", "er", "zet", "om",
    "cijfers", "vorige", "afgelopen", "kwartaal", "maand", "vorig", "jaar",
}  # fmt: skip

_NL_STRONG = {
    "graag",
    "alsjeblieft",
    "alstublieft",
    "gesprek",
    "bestand",
    "presentatie",
    "opslaan",
    "bewaar",
    "cijfers",
    "vorige",
    "afgelopen",
    "kwartaal",
    "maak",
}

TEXT = {
    "en": {
        "ready": "Your {label} export of this conversation is ready: *<{url}|Download the {label} file>*\n"
        "It holds {answers} with the answer text{tables}.",
        "answers": ("1 question", "{n} questions"),
        "tables": (" and 1 result table", " and {n} result tables"),
        "empty": "There is nothing to export yet: ask your question first, then ask for the export as {label}.",
        "subtitle": "Exported from the chat on {date} · {answers}",
        "result": "Result",
        "chart": "Chart: {title} (shown in the chat; its data is in the table below)",
        "chart_pptx": "Chart: {title}",
        "footer": "{title} · exported from the chat · figures as shown in the chat",
        "deck_ready": "Your PowerPoint deck of this answer is ready: *<{url}|Download the PowerPoint file>*",
        "report_ready": "Your {label} report of this answer is ready: *<{url}|Download the {label} file>*",
        "deck_off": "I cannot make the deck: {why} You can still ask the question itself (\"{topic}\") and get the "
        "answer here in the chat.",
        "deck_off_tools": "Export is not among the tools you chose for this chat. Choose Export, or Auto, in Tools.",
        "deck_off_admin": "the PowerPoint tool is switched off for your organisation (Admin → Tools).",
        "deck_none": "No deck was made: there is no data answer to put in it.",
    },
    "nl": {
        "ready": "Je {label}-export van dit gesprek staat klaar: *<{url}|Download het {label}-bestand>*\n"
        "Het bevat {answers} met de antwoordtekst{tables}.",
        "answers": ("1 vraag", "{n} vragen"),
        "tables": (" en 1 resultaattabel", " en {n} resultaattabellen"),
        "empty": "Er is nog niets om te exporteren: stel eerst je vraag en vraag daarna om de export als {label}.",
        "subtitle": "Geëxporteerd uit de chat op {date} · {answers}",
        "result": "Resultaat",
        "chart": "Grafiek: {title} (te zien in de chat; de gegevens staan in de tabel hieronder)",
        "chart_pptx": "Grafiek: {title}",
        "footer": "{title} · geëxporteerd uit de chat · cijfers zoals getoond in de chat",
        "deck_ready": "Je PowerPoint-deck van dit antwoord staat klaar: *<{url}|Download het PowerPoint-bestand>*",
        "report_ready": "Je {label}-rapport van dit antwoord staat klaar: *<{url}|Download het {label}-bestand>*",
        "deck_off": "Ik kan de deck niet maken: {why} Je kunt de vraag zelf (\"{topic}\") nog wel stellen en het "
        "antwoord hier in de chat krijgen.",
        "deck_off_tools": "Exporteren staat niet bij de tools die je voor deze chat koos. Kies Exporteren, of Auto, bij "
        "Tools.",
        "deck_off_admin": "de PowerPoint-tool is uitgeschakeld voor je organisatie (Admin → Tools).",
        "deck_none": "Er is geen deck gemaakt: er is geen data-antwoord om erin te zetten.",
    },
}


def language(message: str) -> str:
    """``nl`` when the request is Dutch (two Dutch words, or an unmistakable Dutch export verb), else ``en``."""
    words = re.findall(r"[a-zà-ÿ]+", (message or "").lower())
    hits = sum(w in _NL_MARKERS for w in words)
    strong = any(w.startswith("exporteer") or w in _NL_STRONG for w in words)
    return "nl" if hits >= 2 or strong else "en"


def export_format(message: str) -> Format | None:
    """The format the person asks the conversation to be exported to, or None when the message is not an export."""
    text = " ".join((message or "").lower().split())
    if not text or len(text) > 300 or not _ASK.search(text):
        return None
    found = [fmt for fmt, pat in _FORMATS if pat.search(text)]
    return found[0] if len(found) == 1 else None  # type: ignore[return-value]


# "create a deck on last week's numbers": a deck verb, a deck word, then what the deck is about
_DECK_VERB = re.compile(
    r"\b(create|make|build|generate|prepare|produce|draft|put together|give me|get me|i need|i want|can you do"
    r"|maak|bouw|genereer|stel|zet|geef|ik wil|ik heb)\b"
)
_DECK_WORD = re.compile(
    r"\b(?:an?\s+|een\s+|the\s+|de\s+)?(?:short\s+|korte\s+|small\s+|kleine\s+)?"
    r"(?:slide ?deck|deck|slides|powerpoint(?:\s+(?:deck|presentation|presentatie))?|pptx?|presentation|presentatie"
    r"|(?:pdf\s+|word\s+)?(?:report|rapport|rapportage|verslag|summary document|document))\b"
)
_REPORT_WORD = re.compile(r"\b(report|rapport|rapportage|verslag|document)\b")
_WORD_FILE = re.compile(r"\b(word|docx?)\b")
_DECK_LEAD = re.compile(
    r"^(?:\s*(?:for me|for us|please|voor mij|voor me|voor ons|graag|alsjeblieft|alstublieft|,|:|-))*\s*"
)
_DECK_TOPIC = re.compile(r"^(?:on|about|of|for|covering|with|over|van|met|voor|op basis van|based on)\s+(.+)$")
# a topic that only points back at the chat is the conversation export, not a new data question
_DECK_BACK = re.compile(
    r"^(?:this|that|it|these|those|the above|above|this (?:conversation|chat|answer|thread)|our (?:conversation|chat)"
    r"|the (?:conversation|chat|answer|answers)|dit|dat|het|deze|hierboven|dit (?:gesprek|antwoord)|het gesprek"
    r"|ons gesprek|de chat|deze chat|het antwoord|de antwoorden)\b"
)


def deck_request(message: str) -> str | None:
    """The data question of a request to make a deck about it ("create a deck on last week's numbers" -> "last
    week's numbers"); None when the message is not one (an export of the conversation itself stays an export)."""
    text = " ".join((message or "").split())
    low = text.lower()
    if not text or len(text) > 300 or not _DECK_VERB.search(low):
        return None
    m = _DECK_WORD.search(low)
    if m is None:
        return None
    rest = text[m.end() :]
    rest = rest[_DECK_LEAD.match(rest.lower()).end() :]  # type: ignore[union-attr]
    t = _DECK_TOPIC.match(rest.strip().rstrip("?.!").strip())
    if t is None:
        return None
    topic = t.group(1).strip()
    topic = re.sub(r"(?i)\s*(?:,?\s*(?:please|graag|alsjeblieft|alstublieft))+$", "", topic).strip()
    if len(topic) < 3 or _DECK_BACK.match(topic.lower()):
        return None
    return topic


def download_path(
    conversation_id: uuid.UUID | str, fmt: str, lang: str = "en", turn: int | None = None
) -> str:
    path = f"/api/chat/export?conversation_id={conversation_id}&format={fmt}&lang={lang}"
    return f"{path}&turn={turn}" if turn else path


def _count(lang: str, key: str, n: int) -> str:
    one, many = TEXT[lang][key]
    return one if n == 1 else many.format(n=n)


def reply(
    conversation_id: uuid.UUID | str,
    fmt: str,
    counts: tuple[int, int],
    lang: str = "en",
) -> str:
    """The chat answer to an export request (links use the chat's ``<url|label>`` syntax); it says what the file holds."""
    t = TEXT[lang if lang in TEXT else "en"]
    answers, tables = counts
    if not answers:
        return t["empty"].format(label=LABEL[fmt])
    return t["ready"].format(
        label=LABEL[fmt],
        url=download_path(conversation_id, fmt, lang),
        answers=_count(lang, "answers", answers),
        tables=_count(lang, "tables", tables) if tables else "",
    )


# --------------------------------------------------------------------------- reading the conversation


def _connect() -> psycopg.Connection:
    from auto_ontology.server.chat.conversation_dal import (  # noqa: PLC0415
        get_postgres_connection_string,
    )

    return psycopg.connect(get_postgres_connection_string(), connect_timeout=3)


def load(
    conversation_id: uuid.UUID | str, user_id: str
) -> tuple[str, list[dict[str, Any]]]:
    """(title, messages) of a conversation the user owns; ConversationAccessError otherwise."""
    from auto_ontology.server.chat.conversation_dal import FRONTEND_SCHEMA  # noqa: PLC0415

    cid = str(uuid.UUID(str(conversation_id)))
    with _connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            f"SELECT title, user_id FROM {FRONTEND_SCHEMA}.conversations WHERE id = %s",  # noqa: S608
            (cid,),
        )
        row = cur.fetchone()
        if row is None or row["user_id"] != user_id:
            raise ConversationAccessError(cid)
        cur.execute(
            f"SELECT role, content, sql_code, sql_response FROM {FRONTEND_SCHEMA}.messages "  # noqa: S608
            "WHERE conversation_id = %s ORDER BY created_at ASC, id ASC",
            (cid,),
        )
        return str(row["title"] or "Conversation"), [dict(r) for r in cur.fetchall()]


def _records(sql_response: str | None) -> list[dict[str, Any]]:
    """The stored result table (a JSON-records string, possibly wrapped in a one-item list)."""
    if not sql_response:
        return []
    try:
        value: Any = json.loads(sql_response)
    except (TypeError, ValueError):
        return []
    if isinstance(value, list) and len(value) == 1 and isinstance(value[0], str):
        try:
            value = json.loads(value[0])
        except (TypeError, ValueError):
            return []
    if isinstance(value, list) and all(isinstance(r, dict) for r in value):
        return value
    return []


from auto_ontology.server.chat.answer_check import strip as strip_check  # noqa: E402

_FENCE = re.compile(r"```(chart-carousel|chart)\s*\n([\s\S]*?)```")


def charts_in(content: str) -> list[dict[str, Any]]:
    """The chart specs in a chart bubble (a carousel gives each of its charts)."""
    out: list[dict[str, Any]] = []
    for kind, raw in _FENCE.findall(content or ""):
        try:
            spec = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if not isinstance(spec, dict):
            continue
        if kind == "chart-carousel":
            out += [c for c in spec.get("charts") or [] if isinstance(c, dict)]
        else:
            out.append(spec)
    return out


def _is_export_reply(content: str) -> bool:
    return "/api/chat/export?" in content or content.startswith(
        ("There is nothing to export yet", "Er is nog niets om te exporteren")
    )


def _is_deck_answer(content: str) -> bool:
    """A data answer with a deck link under it ("create a deck on ..."): the answer is kept, the link is not."""
    return "/api/chat/export?" in content and "&turn=" in content


def _without_links(content: str) -> str:
    return "\n".join(line for line in content.splitlines() if "/api/chat/export?" not in line).strip()


def _is_plain_export(content: str) -> bool:
    return bool(export_format(content)) and not deck_request(content)


def _all_turns(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every question with its answer, numbered (``n``) in the order asked; export requests are not questions."""
    out: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for m in messages:
        content = strip_check((m.get("content") or "").strip()).strip()  # no label block in an export (spec 1.3)
        if m["role"] == "user":
            current = None
            if _is_plain_export(content):
                continue
            current = {"question": content, "answer": "", "rows": [], "charts": [], "n": len(out) + 1}
            out.append(current)
        elif current is not None:
            if _is_deck_answer(content):
                content = _without_links(content)
            elif _is_export_reply(content):
                continue
            if m.get("sql_response"):
                current["rows"] = _records(m["sql_response"])
            if content.startswith("```chart"):
                current["charts"] += charts_in(content)
            elif content and not current["answer"]:
                current["answer"] = content
    return out


def turns(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Answered turns: question, answer text, result rows, charts. Export requests and their replies are left out."""
    return [t for t in _all_turns(messages) if t["answer"] or t["rows"] or t["charts"]][-MAX_TURNS:]


def question_count(conversation_id: uuid.UUID | str, user_id: str) -> int:
    """How many questions (not export requests) the conversation holds: the number of the one just asked."""
    return len(_all_turns(load(conversation_id, user_id)[1]))


def request_format(message: str) -> Format:
    """The file a "make me a … on X" request asks for: a deck is PowerPoint; a report or document is PDF, or Word when
    the message names Word."""
    low = " ".join((message or "").split()).lower()
    m = _DECK_WORD.search(low)
    if m and _REPORT_WORD.search(m.group(0)):
        return "docx" if _WORD_FILE.search(low) else "pdf"
    return "pptx"


def deck_reply(conversation_id: uuid.UUID | str, turn: int, lang: str = "en", fmt: Format = "pptx") -> str:
    """The line under a data answer that links its file: a PowerPoint deck, or a PDF / Word report (only that answer,
    drawn by the export engine)."""
    t = TEXT[lang if lang in TEXT else "en"]
    url = download_path(conversation_id, fmt, lang, turn)
    if fmt == "pptx":
        return t["deck_ready"].format(url=url)
    return t["report_ready"].format(url=url, label=LABEL[fmt])


def deck_refusal(topic: str, lang: str, *, by_admin: bool) -> str:
    t = TEXT[lang if lang in TEXT else "en"]
    why = t["deck_off_admin"] if by_admin else t["deck_off_tools"]
    return t["deck_off"].format(why=why, topic=topic)


# --------------------------------------------------------------------------- the document


def _plain(text: str) -> str:
    """The chat's own markup to plain text: links keep their label, chart blocks are dropped."""
    text = re.sub(r"```[\s\S]*?```", "", text)
    text = re.sub(r"\*?<[^|>]+\|([^>]+)>\*?", r"\1", text)
    text = re.sub(r"(?<!\w)\*([^*\n]+)\*(?!\w)", r"\1", text)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def heading(name: str) -> str:
    """A column name as a reader reads it: ``total_invoiced_revenue_usd`` -> ``Total invoiced revenue (USD)``."""
    words = str(name).replace("_", " ").strip().split()
    if not words:
        return str(name)
    if words[-1].lower() in {"usd", "aed", "eur", "sar", "omr", "gbp"}:
        words[-1] = f"({words[-1].upper()})"
    text = " ".join(words)
    return text[:1].upper() + text[1:]


def _table(
    records: list[dict[str, Any]], caption: str, columns: list[str] | None = None
) -> Table:
    cols = (columns or list(dict.fromkeys(k for r in records[:50] for k in r)))[
        :MAX_COLS
    ]
    rows = [[r.get(c) for c in cols] for r in records[:MAX_ROWS]]
    return Table(
        columns=[heading(c) for c in cols],
        rows=rows,
        caption=caption,
        total_rows=len(records),
    )


def _chart_table(spec: dict[str, Any], caption: str) -> Table | None:
    data = [r for r in spec.get("data") or [] if isinstance(r, dict)]
    if data:
        xkey = (spec.get("x") or {}).get("key")
        keys = [xkey] + [s.get("key") for s in spec.get("series") or []]
        cols = [k for k in dict.fromkeys(keys) if k] or None
        return _table(data, caption, cols)
    kpis = [k for k in spec.get("kpis") or [] if isinstance(k, dict)]
    if kpis:
        return _table(
            [
                {"": k.get("label"), " ": k.get("value"), "  ": k.get("sub")}
                for k in kpis
            ],
            caption,
        )
    return None


def counts(answered: list[dict[str, Any]]) -> tuple[int, int]:
    tables = sum(
        bool(t["rows"]) + sum(1 for c in t["charts"] if _chart_table(c, ""))
        for t in answered
    )
    return len(answered), tables


def blocks(
    title: str,
    answered: list[dict[str, Any]],
    lang: str,
    fmt: str,
    today: str,
    org: str | None = None,
) -> list[Block]:
    """The PDF/Word document: organisation, title, then per question its answer, result table and chart tables."""
    t = TEXT[lang if lang in TEXT else "en"]
    out: list[Block] = [
        *([("org", org)] if org else []),
        ("title", title),
        (
            "subtitle",
            t["subtitle"].format(
                date=today, answers=_count(lang, "answers", len(answered))
            ),
        ),
    ]
    for i, turn in enumerate(answered, 1):
        out.append(("h", f"{i}. {turn['question']}"))
        if turn["answer"]:
            out += [("p", para) for para in _plain(turn["answer"]).split("\n")]
        if turn["rows"]:
            out.append(("table", _table(turn["rows"], t["result"])))
        for spec in turn["charts"]:
            name = str(spec.get("title") or t["result"])
            table = _chart_table(spec, name)
            out.append(("note", t["chart"].format(title=name)))
            if table is not None:
                out.append(("table", table))
    return out


def build(
    conversation_id: uuid.UUID | str,
    user_id: str,
    fmt: str,
    lang: str = "en",
    turn: int | None = None,
) -> tuple[bytes, str]:
    """(file bytes, file name). ValueError for an unknown format or a conversation without answers.

    *turn* limits the file to that one question and its answer (the deck a "create a deck on ..." message asked
    for); its title is what the deck is about."""
    from datetime import date  # noqa: PLC0415

    if fmt not in MEDIA:
        raise ValueError(f"unknown export format {fmt!r}")
    lang = lang if lang in TEXT else "en"
    title, messages = load(conversation_id, user_id)
    if turn is not None:
        answered = [
            t for t in _all_turns(messages) if t["n"] == turn and (t["answer"] or t["rows"] or t["charts"])
        ]
        if answered:
            topic = deck_request(answered[0]["question"]) or answered[0]["question"]
            title = topic[:1].upper() + topic[1:]
    else:
        answered = turns(messages)
    if turn is None and (
        answered
        and answered[0]["question"].startswith(title)
        and len(title) < len(answered[0]["question"])
    ):
        title = answered[0][
            "question"
        ]  # the stored title is the first question cut at 50 characters
    if not answered:
        raise ValueError("this conversation has no answers to export yet")
    tenant = _tenant_of(user_id)
    if fmt == "pptx":
        from auto_ontology.server.chat import export_deck  # noqa: PLC0415

        data = export_deck.build(tenant, title, answered, lang)
    else:
        footer = TEXT[lang]["footer"].format(title=title)
        data = render(
            blocks(
                title,
                answered,
                lang,
                fmt,
                date.today().isoformat(),
                getattr(tenant, "display_name", None),
            ),
            fmt,
            footer,
            _style_of(tenant),
        )
    safe = (
        re.sub(r"[^A-Za-z0-9 _-]+", "", title).strip().replace(" ", "_")[:60]
        or "conversation"
    )
    return data, f"{safe}.{fmt}"


def _tenant_of(user_id: str) -> Any:
    """The user's organisation (its name, synthetic flag and tool settings), or None."""
    try:
        from auto_ontology.server import tenancy  # noqa: PLC0415

        return tenancy.for_user(user_id)
    except Exception:  # noqa: BLE001 — an export without the organisation's style still has every figure
        return None


def _style_of(tenant: Any) -> dict[str, Any]:
    """The organisation's PowerPoint format skill (accent, fonts) for the PDF and Word exports too."""
    try:
        from auto_ontology.server.packs import library  # noqa: PLC0415

        return (
            library.format_for(tenant.tenant_id, "powerpoint")
            if tenant is not None
            else {}
        )
    except Exception:  # noqa: BLE001
        return {}


def summary(conversation_id: uuid.UUID | str, user_id: str) -> tuple[int, int]:
    """(answered questions, tables) the export would hold; (0, 0) when there is nothing or no access."""
    try:
        return counts(turns(load(conversation_id, user_id)[1]))
    except ConversationAccessError:
        return 0, 0
