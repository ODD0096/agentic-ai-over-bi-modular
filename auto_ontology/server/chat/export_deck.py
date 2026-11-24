"""The chat export as a PowerPoint deck, drawn by the app's own deck engine (``packs/deck.py``).

Same engine as the PowerPoint tool: the organisation's format skill for that tool (Admin → Tools: Storyline, Minimal,
Board print or the organisation's own — accent, fonts, decision boxes), the 16:9 storyline frame with the
organisation's name, and native charts and tables. Each answered question gets an answer slide; each chart in the
chat becomes the engine's chart slide (native chart plus its table) from the chart's own rows; each result table
becomes native table slides (continued over as many slides as needed, up to a stated cap). Titles are never cut:
the engine sizes them to fit. Nothing is recomputed: every figure is a value the chat showed.
"""

from __future__ import annotations

from datetime import date
from typing import Any

ROWS_PER_SLIDE = 13
MAX_TABLE_SLIDES = 8

TEXT = {
    "en": {
        "scope": "Chat export · {n}",
        "basis": "from this chat: every figure is a value the chat showed, from the query named on its slide.",
        "answer": "Answer",
        "question": "Question {i} of {n}",
        "result": "Result",
        "part": "{title} ({k}/{m})",
        "more": "First {shown} of {total} rows; the PDF and Word exports hold up to 1,000.",
        "chat": "chat answer",
        "table_of": "Table: {title}",
    },
    "nl": {
        "scope": "Chat-export · {n}",
        "basis": "uit deze chat: elk cijfer is een waarde die de chat toonde, uit de query die op de slide staat.",
        "answer": "Antwoord",
        "question": "Vraag {i} van {n}",
        "result": "Resultaat",
        "part": "{title} ({k}/{m})",
        "more": "Eerste {shown} van {total} rijen; de PDF- en Word-export bevatten er tot 1.000.",
        "chat": "chatantwoord",
        "table_of": "Tabel: {title}",
    },
}


def _fmt_for(name: str, spec_format: str | None = None) -> str | None:
    n = (name or "").lower()
    if spec_format == "currency" or any(
        n.endswith(c) for c in ("_usd", "_aed", "_eur", "_sar", "_omr", "_gbp")
    ):
        return "money"
    return None


def chart_tile(spec: dict[str, Any]) -> dict[str, Any] | None:
    """A chat chart spec as a deck-engine tile (bars or line with its rows), or None when it has no drawable data."""
    data = [r for r in spec.get("data") or [] if isinstance(r, dict)]
    xkey = (spec.get("x") or {}).get("key")
    series = [s for s in spec.get("series") or [] if s.get("key")]
    if not data or not xkey or not series:
        return None
    nums = all(
        isinstance(r.get(s["key"]), (int, float)) or r.get(s["key"]) is None
        for r in data
        for s in series
    )
    if not nums:
        return None
    f = _fmt_for(series[0]["key"], (spec.get("y") or {}).get("format"))
    kind = spec.get("type")
    if kind in ("line", "area"):
        rows = [
            {
                "x": r.get(xkey),
                "series": s.get("label") or s["key"],
                "value": r.get(s["key"]),
            }
            for r in data
            for s in series
        ]
        return {
            "type": "line",
            "rows": rows,
            "format": f,
            "order": [s.get("label") or s["key"] for s in series],
        }
    if len(series) == 1:
        rows = [
            {"label": r.get(xkey), "value": r.get(series[0]["key"])} for r in data[:40]
        ]
        return {"type": "bars", "rows": rows, "format": f}
    return None


def table_tiles(
    records: list[dict[str, Any]], title: str, t: dict[str, str]
) -> list[tuple[str, dict[str, Any]]]:
    """Native table slides for result rows: (slide title, tile), continued over several slides."""
    from auto_ontology.server.chat.export import heading  # noqa: PLC0415

    if not records:
        return []
    keys = list(dict.fromkeys(k for r in records[:50] for k in r))[:8]
    cols = [
        {"key": k, "label": heading(k), **({"format": f} if (f := _fmt_for(k)) else {})}
        for k in keys
    ]
    chunks = [
        records[i : i + ROWS_PER_SLIDE] for i in range(0, len(records), ROWS_PER_SLIDE)
    ][:MAX_TABLE_SLIDES]
    out = []
    for k, chunk in enumerate(chunks, 1):
        name = (
            t["part"].format(title=title, k=k, m=len(chunks))
            if len(chunks) > 1
            else title
        )
        out.append((name, {"type": "table", "columns": cols, "rows": chunk}))
    return out


def build(tenant: Any, title: str, answered: list[dict[str, Any]], lang: str) -> bytes:
    """The deck, in the organisation's PowerPoint format skill."""
    from auto_ontology.server.chat.export import _count, _plain  # noqa: PLC0415
    from auto_ontology.server.packs import deck as DK  # noqa: PLC0415
    from auto_ontology.server.packs import library  # noqa: PLC0415

    t = TEXT[lang if lang in TEXT else "en"]
    org = getattr(tenant, "display_name", None) or "Your organisation"
    synthetic = bool(getattr(tenant, "synthetic", False))
    settings = (
        library.format_for(tenant.tenant_id, "powerpoint")
        if tenant is not None
        else None
    )
    n = len(answered)
    scope = t["scope"].format(n=_count(lang, "answers", n))
    with DK.theme(settings):
        d = DK.StoryDeck(
            org, title, date.today().strftime("%d %b %Y"), scope, synthetic
        )
        d.cover(
            title,
            [x["question"] for x in answered][:6],
            DK.made_now(),
            basis=t["basis"],
        )
        for i, turn in enumerate(answered, 1):
            sources = [t["chat"]]
            story = DK.Story(turn["question"], t["question"].format(i=i, n=n))
            s = d.slide(story, sources)
            answer = _plain(turn["answer"]) if turn["answer"] else ""
            if answer:
                DK._text(
                    s,
                    DK.L,
                    DK.Inches(1.75),
                    DK.CW,
                    DK.Inches(4.4),
                    answer,
                    15,
                    False,
                    DK.TEXT,
                )  # noqa: SLF001
            for spec in turn["charts"]:
                name = str(spec.get("title") or t["result"])
                tile = chart_tile(spec)
                data = [r for r in spec.get("data") or [] if isinstance(r, dict)]
                if tile is not None:
                    d.tile(
                        {**tile, "sources": sources}, DK.Story(name, turn["question"])
                    )
                # the chart slide's own table holds the largest 12; every row follows on table slides
                if tile is None or len(data) > 12:
                    label = (
                        t["table_of"].format(title=name) if tile is not None else name
                    )
                    for slide_title, tt in table_tiles(data, label, t):
                        d.tile(
                            {**tt, "sources": sources},
                            DK.Story(slide_title, turn["question"]),
                        )
            if turn["rows"]:
                tiles = table_tiles(turn["rows"], t["result"], t)
                for slide_title, tt in tiles:
                    d.tile(
                        {**tt, "sources": sources},
                        DK.Story(slide_title, turn["question"]),
                    )
                shown = min(len(turn["rows"]), ROWS_PER_SLIDE * MAX_TABLE_SLIDES)
                if shown < len(turn["rows"]):
                    DK._text(  # noqa: SLF001
                        d.p.slides[-1], DK.L, DK.Inches(6.45), DK.CW, DK.Inches(0.3),
                        t["more"].format(shown=shown, total=len(turn["rows"])), 9, False, DK.MUTED,
                    )  # fmt: skip
        return d.bytes()
