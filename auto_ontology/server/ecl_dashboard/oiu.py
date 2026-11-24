"""Open Intelligent UI answers: the chat answer as one generated, interactive widget.

The technique is "Open Generative UI" from Open Intelligent UI (github.com/CopilotKit/OpenIntelligentUI,
MIT; see apps/app/src/components/generative-ui/open-generative-ui/ and
apps/agent/skills/advanced-visualization/SKILL.md). Their runtime (CopilotKit, a Deep Agent and the
Jev router through the TypeSafe API) is not used: the model here writes the widget straight from the
answer's rows, and a data-shape rule picks table or chart.

Per answer the model streams one self-contained widget as parts, in this fixed order:

    initialHeight -> placeholderMessages -> css -> html -> jsFunctions -> jsExpressions

The browser shows it in a sandboxed iframe (scripts only, no same origin). The rows are not in the
widget: the frame receives them as window.ECL_DATA, and the widget reads every figure from there.
Before a widget is stored the server checks it:

  - every part is there, within size limits, with no storage, network or eval calls;
  - it reads ECL_DATA;
  - no figure of the rows is typed into its css, html or js (raw, rounded, or as K/M/B).

A refused widget goes back to the model with what to fix, at most ATTEMPTS times. Stored widgets are
kept per chat message, so a reloaded chat draws the same widget over the message's rows.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Iterator, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from auto_ontology.utils.llm_invoke import get_llm_client

from . import store

router = APIRouter()

ATTEMPTS = 3
MAX_WIDGET = 60_000
PARTS = ("initialHeight", "placeholderMessages", "css", "html", "jsFunctions", "jsExpressions")
_MARK = re.compile(r"^@@(initialHeight|placeholderMessages|css|html|jsFunctions|jsExpressions|end)[ \t]*$", re.M)
_FENCE = re.compile(r"^\s*```[a-zA-Z]*\s*$", re.M)

# --------------------------------------------------------------------------- the design skill

DESIGN_SKILL = """\
You build ONE interactive answer widget for ECL Narrator, an IFRS 9 expected-credit-loss app of a bank.
It is shown inside the chat, in a sandboxed iframe that already holds the house design system.

OUTPUT FORMAT — exactly these sections, in this order, each marker alone on its own line, nothing before
the first marker, no Markdown fences:
@@initialHeight
<one integer: the expected height in px, 160-700>
@@placeholderMessages
<two or three short lines shown while you write, e.g. "Reading the stage split…">
@@css
<widget-specific CSS only; the theme below is already loaded>
@@html
<the body markup; readable before any script runs; include <p id="status" role="status"></p>>
@@jsFunctions
<classic-script function declarations (no top-level await, no static import)>
@@jsExpressions
<small invocations, one per block, blocks separated by a line containing only --->
@@end

DATA — the most important rule:
- The answer's rows are in window.ECL_DATA = { rows: [...], columns: [...], lang, question }. ECL.rows and
  ECL.columns are the same. Read EVERY figure from there. Never type a figure, amount, percentage, count or
  date from the data into the css, html or js — the server refuses a widget that does. Headings and
  labels are words; values are filled in by script.
- Do not compute new business figures except plain arithmetic on the rows (sum, share of total,
  difference); say in the widget how a derived figure is computed.

READY-MADE VISUALS — use these for every standard visual (they are tested: labels in their own column,
values beside the bar, never overlapping; hover labels; differences coloured; RTL; the reader's currency):
- ECL.ui.bars('#chart', { label: 'product_name', value: 'ecl', sort: 'desc', ask: 'Why is ECL high for {label}?' })
- ECL.ui.bars('#chart', { label: 'counterparty', value: 'revenue', group: 'product' })  ← two categories: a block per group
- ECL.ui.diverging('#chart', { label: 'product_name', value: 'ecl_change', measure: 'ecl' })  ← for changes
- ECL.ui.donut('#chart', { label: 'ifrs9_stage', value: 'ecl', caption: 'Total ECL' })  ← part-to-whole, 2-8 parts
- ECL.ui.line('#chart', { x: 'snapshot_date', y: ['ecl'], area: false })  ← over time
- ECL.ui.table('#table', { columns: ['region_name', 'ecl', 'ecl_change'] })  ← sortable, formatted
- ECL.ui.kpis('#kpis', [{ label: 'Total ECL', column: 'ecl', agg: 'sum' }, { label: 'Largest change', column: 'ecl_change', agg: 'max' }])
  ← over several rows ALWAYS pass agg ('sum' | 'avg' | 'max' | 'min') and say it in the label; row: i reads one row
Each takes a container element or selector that is already in your html (a plain div; no .chart-box needed). Do NOT draw bars, lines or
doughnuts yourself with divs/CSS/SVG; write custom drawing only for an interaction these do not offer.
A typical widget: a one-line title (h3), at most a .kpis row, ONE ready-made visual, a "Show table" pill
that swaps the visual for ECL.ui.table, and <p id="status" role="status"></p>.
A KPI comes only from ECL.ui.kpis on a column of the rows (agg: 'sum' for a total, e.g. { label: 'Total revenue',
column: 'revenue', agg: 'sum' }); never add up figures in your own code and never reshape the rows into a wide table.

HELPERS already in the frame (use them; do not re-implement):
- ECL.fmt(value, column) formats by the column's meaning (money as $165.66M, ratios as %, counts);
  ECL.money(v), ECL.pct(v) (a ratio 0.0465 -> 4.65%), ECL.num(v), ECL.date(iso), ECL.label(column).
- Differences: ECL.delta(value, measure) -> { text, color, cls } with the sign and the colour by meaning;
  ECL.tone(value, measure) -> the colour only. Use them for EVERY change, movement, delta or difference.
- ECL.chart(Chart) applies the house theme to Chart.js (fonts, colours, a tooltip that follows the
  pointer) — call it once after importing Chart. ECL.palette is the series palette.
- ECL.tip.show(event, title, [[label, value, color?], …]), ECL.tip.move(event), ECL.tip.hide() — a hover
  label that follows the pointer, for SVG/HTML visuals.
- ECL.ask(text) asks the chat a follow-up question (only on a user click, never on load).
- ECL.lang is 'en' or 'ar'; ECL.rtl is true for Arabic.

DIFFERENCES ARE COLOURED (always): a change/movement/delta/difference shows its sign (+ or −) and is
coloured by meaning. For risk measures (ECL, allowance, loss, provision, Stage 2, Stage 3, PD, LGD, DPD,
coverage, impaired) an increase is red #C4113A and a decrease green #2F8A00; for other measures an
increase is green and a decrease red; exactly zero is black #0B0B0F. ECL.delta / ECL.tone do this.

LIBRARIES: bare imports through the import map — 'chart.js/auto' and 'd3' — only inside async functions:
  async function draw(){ const { default: Chart } = await import('chart.js/auto'); ECL.chart(Chart); … }
and a jsExpression like  draw().catch(e => ECL.fail(e))
No other URLs, no fetch, XMLHttpRequest, WebSocket, localStorage, sessionStorage, cookies, indexedDB,
eval or new Function; no parent or top window access. Render data strings with textContent.

HOUSE STYLE (light only): ink #0B0B0F, muted #6C6C76, violet #5A00DB (primary series, active state), lime
#B6F23A (accent, sparingly), card #F4F4F5, line #E3E3E8; font Inter Tight (already set); radius 14-16px.
Pre-styled classes: .card, .kpis + .kpi (.kpi-label, .kpi-value), table.ecl (th, td.num), .chart-box (a
bounded chart container, set its height in css), .pill buttons, .muted, .tone-red/.tone-green/.tone-black.
Compact: one clear visual, a one-line title that answers the question, and at most one small control
(sort, toggle between chart and table, or a metric switch). Collapse without horizontal scroll at 360px.
Give canvas/SVG visuals a text alternative (aria-label or a small table). Respect reduced motion.
"""

ARABIC = """
ARABIC: the reader uses Arabic. Write every visible word in Modern Standard Arabic (titles, labels,
buttons, placeholder messages), put dir="rtl" on the root element, and format all values with the ECL
helpers (they write Arabic digits and units). Time axes still run left to right.
"""


def _visualization(rows: list[dict[str, Any]]) -> str:
    """Our data-shape rule (instead of the Jev router): which ready-made visual the widget uses."""
    cols = list(rows[0].keys())
    nums = [c for c in cols if _number(rows[0].get(c)) is not None and not _is_date(rows[0].get(c))]
    dates = [c for c in cols if _is_date(rows[0].get(c))]
    cats = [c for c in cols if c not in nums and c not in dates]
    change = [c for c in nums if re.search(r"change|movement|delta|diff|variance|increase|decrease", c, re.I)]
    main = (change or nums or [None])[0]
    label = cats[0] if cats else (dates[0] if dates else cols[0])
    toggle = " Add a 'Show table' pill that swaps it for ECL.ui.table."
    if not nums:
        return "ECL.ui.table with all columns."
    if dates and len(rows) > 2:
        return f"ECL.ui.line with x '{dates[0]}' and y {nums[:3]}." + toggle
    if len(cols) > 6 or len(rows) > 40:
        return "ECL.ui.table with all columns (sortable)."
    if change and cats:
        return (f"ECL.ui.diverging with label '{label}' and value '{change[0]}' (a difference: signed and coloured);"
                f" if there are level columns too, show them in the table." + toggle)
    if cats and len(nums) == 1 and 2 <= len(rows) <= 8 and re.search(r"share|stage|segment|split|mix", " ".join(cols), re.I):
        return f"ECL.ui.donut with label '{label}' and value '{nums[0]}'." + toggle
    if len(cats) >= 2:
        # two categories (e.g. product and counterparty): one block of bars per value of the smaller one
        distinct = {c: len({str(r.get(c)) for r in rows}) for c in cats[:2]}
        group = min(distinct, key=lambda c: distinct[c])
        inner = next(c for c in cats[:2] if c != group)
        return (f"ECL.ui.bars with label '{inner}', value '{main}' and group '{group}' (one block of bars per {group}),"
                f" sorted descending. Do not pivot the rows into a wide table yourself." + toggle)
    if cats:
        return f"ECL.ui.bars with label '{label}' and value '{main}', sorted descending." + toggle
    return f"ECL.ui.kpis for {nums[:4]}."


# --------------------------------------------------------------------------- checks


def _number(v: Any) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str) and re.fullmatch(r"-?\d+(?:\.\d+)?", v.strip()):
        return float(v)
    return None


def _is_date(v: Any) -> bool:
    return isinstance(v, str) and bool(re.match(r"^\d{4}-\d{2}-\d{2}", v))


def _sig(text: str) -> int:
    """Significant digits of a written number ('165.66' -> 5, '0.09' -> 1, '12' -> 2)."""
    digits = re.sub(r"[^0-9]", "", text.split("e")[0]).lstrip("0")
    return len(digits)


def _plain(x: float) -> str:
    return f"{x:.6f}".rstrip("0").rstrip(".")


def figure_forms(rows: list[dict[str, Any]]) -> set[float]:
    """Every way a figure of the rows could be typed into code with three or more significant digits:
    raw, rounded to 0/1/2 decimals, in K/M/B, and a ratio as a percentage."""
    forms: set[float] = set()
    for row in rows:
        for v in row.values():
            n = _number(v)
            if n is None or n == 0:
                continue
            scaled = [n / s for s in (1, 1e3, 1e6, 1e9) if abs(n / s) >= 1 or s == 1]
            if abs(n) < 1:
                scaled.append(n * 100)
            for x in scaled:
                for cand in [x] + [round(x, d) for d in (0, 1, 2)]:
                    if _sig(_plain(abs(cand))) >= 3:
                        forms.add(round(abs(cand), 6))
    return forms


_LITERAL = re.compile(r"(?<![\w#.@])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")
_BANNED = [
    (re.compile(r"\blocalStorage\b|\bsessionStorage\b|document\.cookie|\bindexedDB\b"), "uses browser storage"),
    (re.compile(r"\bfetch\s*\(|XMLHttpRequest|\bWebSocket\b|\bEventSource\b|navigator\.sendBeacon"), "makes a network call"),
    (re.compile(r"\beval\s*\(|new\s+Function\s*\("), "uses eval / new Function"),
    (re.compile(r"(?<![.\w$])(window\.)?(parent|top|opener)\s*\.(?!postMessage)"), "touches the parent window (use ECL.ask)"),
    (re.compile(r"<script[^>]+src\s*=\s*['\"](?!https://cdn\.jsdelivr\.net/)", re.I), "loads a script from an unknown host"),
]


def literal_figures(widget: dict[str, Any], forms: set[float]) -> list[str]:
    """Figures of the rows that appear typed into the widget's css, html or js."""
    code = "\n".join([widget.get("css", ""), widget.get("html", ""), widget.get("jsFunctions", ""),
                      "\n".join(widget.get("jsExpressions", []))])
    found: list[str] = []
    for m in _LITERAL.finditer(code):
        tok = m.group(0).rstrip(",")
        if _sig(tok) < 3:
            continue
        try:
            val = round(abs(float(tok.replace(",", ""))), 6)
        except ValueError:
            continue
        if val in forms and tok not in found:
            found.append(tok)
    return found


def check(widget: dict[str, Any], rows: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    for part in ("css", "html"):
        if not widget.get(part, "").strip():
            errors.append(f"the @@{part} section is missing or empty")
    size = sum(len(widget.get(p, "")) for p in ("css", "html", "jsFunctions")) + sum(len(e) for e in widget.get("jsExpressions", []))
    if size > MAX_WIDGET:
        errors.append(f"the widget is too large ({size} characters, at most {MAX_WIDGET}); make it simpler")
    html = widget.get("html", "")
    # only code is searched for forbidden calls: the js parts, inline scripts and on* handlers (not prose)
    code = "\n".join([widget.get("jsFunctions", ""), "\n".join(widget.get("jsExpressions", [])),
                      *re.findall(r"<script\b[^>]*>([\s\S]*?)</script>", html, re.I),
                      *re.findall(r"\son\w+\s*=\s*[\"']([^\"']*)[\"']", html, re.I)])
    for rx, why in _BANNED:
        if rx.search(code if "script" not in why else html):
            errors.append(f"the widget {why}, which the sandbox does not allow")
    if rows and not re.search(r"ECL_DATA|ECL\.rows|ECL\.data|ECL\.fmt|ECL\.ui\.", code + html):
        errors.append("the widget does not read the answer's data (ECL.rows / window.ECL_DATA)")
    typed = literal_figures(widget, figure_forms(rows))
    if typed:
        errors.append("these figures of the data are typed into the code: " + ", ".join(typed[:8])
                      + " — read them from ECL.rows and format them with ECL.fmt / ECL.delta instead")
    return errors


# --------------------------------------------------------------------------- parsing the stream


def _unfence(text: str) -> str:
    return _FENCE.sub("", text)


def parse(text: str) -> dict[str, Any]:
    """The finished widget from the model's text (sections by marker)."""
    marks = list(_MARK.finditer(text))
    body: dict[str, str] = {}
    for i, m in enumerate(marks):
        name = m.group(1)
        if name == "end":
            break
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        body[name] = _unfence(text[m.end():end]).strip()
    height = re.search(r"\d+", body.get("initialHeight", ""))
    return {
        "initialHeight": max(120, min(int(height.group(0)) if height else 320, 900)),
        "placeholderMessages": [ln.strip() for ln in body.get("placeholderMessages", "").splitlines() if ln.strip()][:4],
        "css": body.get("css", ""),
        "html": body.get("html", ""),
        "jsFunctions": body.get("jsFunctions", ""),
        "jsExpressions": [e.strip() for e in re.split(r"^\s*---\s*$", body.get("jsExpressions", ""), flags=re.M) if e.strip()],
    }


class _Sections:
    """Turns the growing model text into part deltas: only whole lines count, so a marker is never split."""

    def __init__(self) -> None:
        self.sent: dict[str, int] = {}
        self.closed: set[str] = set()

    def feed(self, text: str, final: bool = False) -> list[dict[str, Any]]:
        stable = text if final else text[: text.rfind("\n") + 1]
        marks = list(_MARK.finditer(stable))
        events: list[dict[str, Any]] = []
        for i, m in enumerate(marks):
            name = m.group(1)
            if name == "end":
                break
            start = m.end() + 1 if stable[m.end(): m.end() + 1] == "\n" else m.end()
            nxt = marks[i + 1].start() if i + 1 < len(marks) else len(stable)
            content = stable[start:nxt]
            sent = self.sent.get(name, 0)
            if len(content) > sent:
                events.append({"t": "part", "name": name, "d": content[sent:]})
                self.sent[name] = len(content)
            if (i + 1 < len(marks) or final) and name not in self.closed:
                self.closed.add(name)
                events.append({"t": "partEnd", "name": name})
        return events


# --------------------------------------------------------------------------- generation


def _describe(rows: list[dict[str, Any]]) -> str:
    cols = list(rows[0].keys())
    kinds = []
    for c in cols:
        v = rows[0].get(c)
        kinds.append(f"{c} ({'date' if _is_date(v) else 'number' if _number(v) is not None else 'text'})")
    sample = json.dumps(rows[:2], default=str)
    # the shape and two rows tell the model what it is drawing; the widget itself gets the rows at run time
    return f"Columns: {', '.join(kinds)}.\nRows: {len(rows)}.\nThe first rows, for their shape only: {sample}"


def stream(question: str, rows: list[dict[str, Any]], lang: str) -> Iterator[dict[str, Any]]:
    llm = get_llm_client(model=str(getattr(get_llm_client(), "model_name", "")) + "-fast", max_tokens=8192)
    system = DESIGN_SKILL + (ARABIC if lang == "ar" else "")
    vis = _visualization(rows)
    yield {"t": "start", "visualization": vis}
    errors: list[str] = []
    for attempt in range(1, ATTEMPTS + 1):
        ask = (f"Question: {question or 'Show the answer'}\n\n{_describe(rows)}\n\nVisualization: {vis}\n"
               "Write the widget now, starting with @@initialHeight.")
        if errors:
            ask += "\n\nYour previous widget was refused:\n- " + "\n- ".join(errors) + "\nWrite a corrected widget."
            yield {"t": "retry", "attempt": attempt, "errors": errors}
        sections = _Sections()
        text = ""
        started = time.time()
        for chunk in llm.stream([SystemMessage(content=system), HumanMessage(content=ask)]):
            piece = chunk.content if isinstance(chunk.content, str) else ""
            if not piece:
                continue
            text += piece
            yield from sections.feed(text)
        yield from sections.feed(text, final=True)
        widget = parse(text)
        errors = check(widget, rows)
        if not errors:
            yield {"t": "done", "widget": widget, "attempts": attempt, "seconds": round(time.time() - started, 1)}
            return
    yield {"t": "error", "message": "The widget was refused: " + "; ".join(errors)}


# --------------------------------------------------------------------------- storage + routes

_ready = False


def _ensure() -> None:
    global _ready
    if _ready:
        return
    store._q("""
        CREATE TABLE IF NOT EXISTS oiu_widget (
            message_id text PRIMARY KEY,
            question text NOT NULL DEFAULT '',
            lang text NOT NULL DEFAULT 'en',
            widget jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now()
        )""")
    # whose answer it is (roadmap spec 0.4); rows from before have none and are not served
    store._q("ALTER TABLE oiu_widget ADD COLUMN IF NOT EXISTS owner text")
    _ready = True


def save(message_id: str, question: str, lang: str, widget: dict[str, Any], owner: str | None = None) -> None:
    """Store the widget for the person who asked; another person's widget with this id is never overwritten."""
    _ensure()
    store._q("INSERT INTO oiu_widget (message_id, question, lang, widget, owner) VALUES (%s, %s, %s, %s::jsonb, %s) "
             "ON CONFLICT (message_id) DO UPDATE SET widget = EXCLUDED.widget, question = EXCLUDED.question, "
             "lang = EXCLUDED.lang, owner = EXCLUDED.owner, created_at = now() "
             "WHERE oiu_widget.owner IS NULL OR oiu_widget.owner = EXCLUDED.owner",
             (message_id, question, lang, json.dumps(widget), owner))


def load(message_id: str) -> dict[str, Any] | None:
    _ensure()
    row = store._q("SELECT widget, lang, owner FROM oiu_widget WHERE message_id = %s", (message_id,), one=True)
    return {"widget": row["widget"], "lang": row["lang"], "owner": row["owner"]} if row else None


class StreamRequest(BaseModel):
    question: str = ""
    message_id: str
    rows: list[dict[str, Any]] = []
    lang: Literal["en", "ar"] = "en"


def _ndjson(events: Iterator[dict[str, Any]]) -> Iterator[str]:
    for ev in events:
        yield json.dumps(ev, default=str) + "\n"


@router.post("/oiu/stream")
def oiu_stream(req: StreamRequest, request: Request) -> StreamingResponse:
    """Write the answer's widget while the model streams it (NDJSON), then check and store it for the caller."""
    owner = (request.headers.get("x-auto-ontology-user-id") or "").strip()
    if not owner:
        raise HTTPException(401, "Sign in first.")

    def run() -> Iterator[dict[str, Any]]:
        rows = req.rows[:200]
        if not rows or not req.message_id.strip():
            yield {"t": "error", "message": "No rows to draw a widget from"}
            return
        try:
            for ev in stream(req.question, rows, req.lang):
                if ev["t"] == "done":
                    save(req.message_id, req.question, req.lang, ev["widget"], owner)
                yield ev
        except Exception as exc:  # noqa: BLE001
            yield {"t": "error", "message": f"{type(exc).__name__}: {exc}"}

    return StreamingResponse(_ndjson(run()), media_type="application/x-ndjson")


@router.get("/oiu/answer/{message_id}")
async def oiu_answer(message_id: str, request: Request) -> dict:
    """The caller's own answer widget (roadmap spec 0.4): another person's is 404; one not written yet, or stored
    before owners were kept, reads as not written (the reader's view writes it again)."""
    uid = (request.headers.get("x-auto-ontology-user-id") or "").strip()
    if not uid:
        raise HTTPException(401, "Sign in first.")
    hit = await run_in_threadpool(load, message_id)
    if not hit or hit.get("owner") is None:  # not written yet: an ordinary answer, not an error
        return {"widget": None}
    if hit["owner"] != uid:
        raise HTTPException(404, "Not found.")
    return {"widget": hit["widget"], "lang": hit["lang"]}
