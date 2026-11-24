"""A dashboard report as a consulting-style storyline deck.

Every slide answers "so what": an action title that states what happened (computed from the tile's own rows), a
subtitle with the measure, period and scope, a native chart next to a compact table of the figures, a takeaway in
bold and, per dashboard, its question as a decision bar. A first slide summarises the largest movements. The words
are made from the rows by code, so every figure is a row of a query whose sources are named on the slide; an optional
narrative pass (a prompt or skill) may rewrite titles and takeaways, but only with figures that are in the facts.
"""

from __future__ import annotations

import contextvars
import io
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

INK = RGBColor(0x11, 0x11, 0x14)
TEXT = RGBColor(0x33, 0x33, 0x38)
MUTED = RGBColor(0x8A, 0x8A, 0x92)
LINE = RGBColor(0xDD, 0xDD, 0xE2)
VIOLET = RGBColor(0x5A, 0x00, 0xDB)
LAVENDER = RGBColor(0xB9, 0xA3, 0xF0)
GREYBAR = RGBColor(0xC6, 0xC6, 0xCE)
CALLOUT = RGBColor(0xF4, 0xF0, 0xFD)
ZEBRA = RGBColor(0xF6, 0xF6, 0xF8)
GOOD = RGBColor(0x1F, 0x7A, 0x3A)
BAD = RGBColor(0xC4, 0x1E, 0x2A)
SERIES = [VIOLET, INK, LAVENDER, RGBColor(0xE0, 0x76, 0x1F), RGBColor(0x0B, 0x6B, 0xCB), RGBColor(0x8A, 0x8A, 0x92)]
SERIF = "Georgia"
SANS = "Arial"
DECISIONS = True  # takeaways of a dashboard's question as a highlighted box (else plain bold text)
# tile types drawn on a slide like another (vertical columns as bars, the exposure list as its table)
SLIDE_AS = {"columns": "bars", "exposures": "table"}
W, H = Inches(13.333), Inches(7.5)
L = Inches(0.55)  # left margin
CW = Inches(12.23)  # content width


# ----------------------------------------------------------------------------------------------- numbers and words


# the money symbol of the dashboard being written about ("$" unless its organisation reports in another currency)
MONEY: contextvars.ContextVar[str] = contextvars.ContextVar("money_symbol", default="$")


def fmt(v: Any, f: str | None = None) -> str:
    if v is None:
        return "—"
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    f = f or "number"
    if f in ("pct", "pct2"):
        return f"{x * 100:.{1 if f == 'pct' else 2}f}%"
    if f in ("money", "money2"):
        a, s, m = abs(x), "−" if x < 0 else "", MONEY.get()
        if a >= 1e9:
            return f"{s}{m}{a / 1e9:.1f}B"
        if a >= 1e6:
            return f"{s}{m}{a / 1e6:.1f}M"
        if a >= 1e3:
            return f"{s}{m}{a / 1e3:.1f}K"
        return f"{s}{m}{a:,.2f}"
    if f == "number1":
        return f"{x:,.1f}"
    if f == "number2":
        return f"{x:,.2f}"
    if x == int(x) or abs(x) >= 100:
        return f"{x:,.0f}"
    return f"{x:,.2f}"


def signed(v: float, f: str | None) -> str:
    s = fmt(abs(v), f)
    return ("+" if v >= 0 else "−") + s


def pct_change(cur: float, prev: float) -> float | None:
    return (cur / prev - 1) if prev not in (0, None) and prev > 0 else None


def month(x: Any) -> str:
    try:
        return datetime.fromisoformat(str(x)[:10]).strftime("%b %Y")
    except ValueError:
        return str(x)


def short_month(x: Any) -> str:
    try:
        return datetime.fromisoformat(str(x)[:10]).strftime("%b %y")
    except ValueError:
        return str(x)


def day(x: Any) -> str:
    try:
        return datetime.fromisoformat(str(x)[:10]).strftime("%d %b %Y")
    except ValueError:
        return str(x)


def short_day(x: Any) -> str:
    try:
        return datetime.fromisoformat(str(x)[:10]).strftime("%d %b")
    except ValueError:
        return str(x)


def is_daily(tile: dict[str, Any], xs: list[str]) -> bool:
    """A series by day (not by month): the tile says so, or its dates are not all the first of a month."""
    return tile.get("x_type") == "day" or any(len(x) >= 10 and x[8:10] != "01" for x in xs)


def verb(change: float, better: str = "up") -> str:
    if abs(change) < 0.005:
        return "held steady at"
    return "rose" if change > 0 else "fell"


@dataclass
class Story:
    """What a slide says: an action title, a subtitle, a takeaway and the facts (figures with their source rows)."""

    title: str
    subtitle: str
    takeaway: str = ""
    facts: list[str] = field(default_factory=list)


def kpi_moves(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Headline figures ranked by the size of their move against the previous period (adverse first)."""
    out = []
    for r in rows:
        v, p = r.get("value"), r.get("prev")
        if not isinstance(v, (int, float)) or not isinstance(p, (int, float)):
            continue
        if r.get("format") in ("pct", "pct2"):
            rel = v - p
        else:
            rel = pct_change(v, p)
            if rel is None:
                continue
        good = (v >= p) == (r.get("better", "up") != "down")
        out.append({**r, "rel": rel, "abs_rel": abs(rel), "good": good})
    return sorted(out, key=lambda m: (m["good"], -m["abs_rel"]))


def kpi_sentence(m: dict[str, Any]) -> str:
    f = m.get("format")
    unit = f" {m['unit']}" if m.get("unit") and f not in ("money", "money2", "pct", "pct2") else ""
    if f in ("pct", "pct2"):
        move = f"{(m['value'] - m['prev']) * 100:+.1f} pp"
    else:
        move = f"{m['rel'] * 100:+.1f}%"
    word = "rose" if m["value"] > m["prev"] else "fell" if m["value"] < m["prev"] else "held"
    if word == "rose" and f not in ("pct", "pct2") and m["rel"] > 3:
        # a move of several times its base reads better as from-to than as a percentage in the thousands
        return f"{m['label']} rose from {fmt(m['prev'], f)} to {fmt(m['value'], f)}{unit}"
    return f"{m['label']} {word} {move.lstrip('+-')} to {fmt(m['value'], f)}{unit}" if word != "held" else f"{m['label']} held at {fmt(m['value'], f)}{unit}"


def story_for(tile: dict[str, Any], scope: str) -> Story:
    """The action title, subtitle and takeaway of a tile, from its rows."""
    rows = tile.get("rows") or []
    t, f = SLIDE_AS.get(tile["type"], tile["type"]), tile.get("format")
    name = tile.get("title") or "Headline figures"
    sub = f"{name} | {scope}"
    if not rows:
        return Story(name, sub, "No rows for this period.")
    try:
        if t == "kpis":
            moves = kpi_moves(rows)
            if moves:
                m = moves[0]
                return Story(kpi_sentence(m), sub, "; ".join(kpi_sentence(x) for x in moves[1:3]) + ".",
                             [kpi_sentence(x) for x in moves])
        if t in ("line", "stacked"):
            xs = sorted({str(r["x"]) for r in rows})
            order = tile.get("order") or sorted({str(r["series"]) for r in rows})
            lead = order[0]
            vals = {str(r["x"]): float(r["value"]) for r in rows if str(r["series"]) == lead and r.get("value") is not None}
            if t == "stacked":
                tot = {x: sum(float(r["value"] or 0) for r in rows if str(r["x"]) == x) for x in xs}
                vals, lead = tot, "Total"
            daily = is_daily(tile, xs)
            when = day if daily else month
            last, first = xs[-1], xs[0] if daily else xs[max(0, len(xs) - 13)]
            cur, base = vals.get(last), vals.get(first)
            ch = pct_change(cur, base) if cur is not None and base is not None else None
            if ch is not None:
                title = f"{lead} {verb(ch)} {abs(ch) * 100:.1f}% to {fmt(cur, f)} {'on' if daily else 'in'} {when(last)}" if abs(ch) >= 0.005 else f"{lead} {verb(ch)} {fmt(cur, f)} {'on' if daily else 'in'} {when(last)}"
                peak_x = max(vals, key=lambda k: vals[k])
                take = f"Compared with {when(first)} ({fmt(base, f)}). Highest {'day' if daily else 'month'}: {when(peak_x)} at {fmt(vals[peak_x], f)}."
                return Story(title, sub, take, [title, take])
        if t == "bars":
            rs = [r for r in rows if isinstance(r.get("value"), (int, float))]
            with_prev = [r for r in rs if isinstance(r.get("prev"), (int, float)) and r["prev"]]
            if with_prev:
                worst = min(with_prev, key=lambda r: (r["value"] / r["prev"] - 1) if r["prev"] > 0 else 0)
                ch = worst["value"] / worst["prev"] - 1 if worst["prev"] > 0 else 0
                title = f"{worst['label']} {verb(ch)} {abs(ch) * 100:.1f}% to {fmt(worst['value'], f)}"
                top = max(rs, key=lambda r: r["value"])
                take = f"{top['label']} is the largest at {fmt(top['value'], f)}."
                return Story(title, sub, take, [title, take])
            top = max(rs, key=lambda r: abs(r["value"]))
            title = f"{top['label']}: {fmt(top['value'], f)}, the largest of {len(rs)}"
            return Story(title, sub, "", [title])
        if t == "pareto":
            tot = sum(float(r["value"] or 0) for r in rows) or 1
            top = max(rows, key=lambda r: float(r["value"] or 0))
            share = float(top["value"]) / tot
            title = f"{top['label']} accounts for {share * 100:.0f}% of the total"
            take = f"{fmt(top['value'], f)} of {fmt(tot, f)} across {len(rows)} causes."
            return Story(title, sub, take, [title, take])
        if t == "waterfall":
            steps = [r for r in rows if r.get("kind") not in ("start", "end")]
            start = next((r for r in rows if r.get("kind") == "start"), None)
            end = next((r for r in rows if r.get("kind") == "end"), None)
            big = min(steps, key=lambda r: float(r["value"] or 0)) if steps else None
            if start and end and big:
                ch = float(end["value"]) - float(start["value"])
                title = f"{big.get('step') or big.get('label')} drove most of the change ({signed(float(big['value']), f)})"
                take = f"From {fmt(start['value'], f)} to {fmt(end['value'], f)} ({signed(ch, f)})."
                return Story(title, sub, take, [title, take])
        if t == "heatmap":
            low = min((r for r in rows if r.get("value") is not None), key=lambda r: float(r["value"]))
            title = f"Lowest: {low['row']} in {month(low['col'])} at {fmt(low['value'], f)}"
            return Story(title, sub, "", [title])
        if t == "events":
            title = f"{len(rows)} events in the period; latest on {rows[0].get('date', '')}"
            take = f"Latest: {rows[0].get('title', '')}. {rows[0].get('detail', '')}"
            return Story(title, sub, take, [title, take])
        if t == "balance":
            tot = sum(float(r["value"] or 0) for r in rows) or 1
            big = max(rows, key=lambda r: float(r["value"] or 0))
            title = f"{big['target']} takes {float(big['value']) / tot * 100:.0f}% of the flow"
            return Story(title, sub, f"{fmt(big['value'], f)} of {fmt(tot, f)}.", [title])
        if t in ("donut", "radar"):
            rs = [r for r in rows if isinstance(r.get("value"), (int, float))]
            tot = sum(float(r["value"]) for r in rs)
            if rs and tot:
                top = max(rs, key=lambda r: float(r["value"]))
                title = f"{top['label']} is {float(top['value']) / tot * 100:.0f}% of the total ({fmt(top['value'], f)} of {fmt(tot, f)})"
                facts = [title]
                moved = [r for r in rs if isinstance(r.get("prev"), (int, float))]
                take = ""
                if moved:
                    big = max(moved, key=lambda r: abs(float(r["value"]) - float(r["prev"])))
                    d = float(big["value"]) - float(big["prev"])
                    ptot = sum(float(r["prev"]) for r in moved)
                    take = (f"Largest move: {big['label']} {signed(d, f)} to {fmt(big['value'], f)}; "
                            f"total {signed(tot - ptot, f)} on the previous period.")
                    facts.append(take)
                return Story(title, sub, take, facts)
        if t == "pairbars":
            names = (tile.get("series") or []) + ["A", "B"]
            na, nb = names[0], names[1]
            tots = [(r, float(r.get("a") or 0) + float(r.get("b") or 0)) for r in rows]
            top, ttop = max(tots, key=lambda x: x[1])
            sa, sb = sum(float(r.get("a") or 0) for r in rows), sum(float(r.get("b") or 0) for r in rows)
            title = f"{top['label']} has the most {na} + {nb}: {fmt(ttop, f)} ({fmt(top.get('a'), f)} + {fmt(top.get('b'), f)})"
            take = f"In all: {na} {fmt(sa, f)}, {nb} {fmt(sb, f)}."
            prev = [r for r in rows if r.get("a_prev") is not None or r.get("b_prev") is not None]
            if prev:
                pt = sum(float(r.get("a_prev") or 0) + float(r.get("b_prev") or 0) for r in prev)
                ct = sum(float(r.get("a") or 0) + float(r.get("b") or 0) for r in prev)
                take += f" Change in the period: {signed(ct - pt, f)}."
            return Story(title, sub, take, [title, take])
        if t == "table":
            cols = tile.get("columns") or []
            label = cols[0]["key"] if cols else list(rows[0].keys())[0]
            num = next((c for c in cols[1:] if c.get("format") in ("money", "number", "number1")), None)
            if num:
                top = max(rows, key=lambda r: float(r.get(num["key"]) or 0))
                title = f"{top[label]} leads on {num['label'].lower()} with {fmt(top[num['key']], num.get('format'))}"
                return Story(title, sub, f"{len(rows)} rows this period.", [title])
    except (ValueError, KeyError, TypeError, ZeroDivisionError):
        pass
    return Story(name, sub, "")


# ----------------------------------------------------------------------------------------------- format


_theme_lock = threading.Lock()


def _rgb(hexs: str, fallback: RGBColor) -> RGBColor:
    try:
        return RGBColor.from_string(hexs.lstrip("#").upper())
    except (ValueError, AttributeError):
        return fallback


@contextmanager
def theme(settings: dict[str, Any] | None):
    """Draw the deck in a format skill's settings (accent, callout colour, fonts, decision boxes); the defaults are
    restored afterwards. Decks are drawn one at a time while a theme is applied, because the drawing reads these
    module settings."""
    global VIOLET, CALLOUT, SERIF, SANS, DECISIONS
    if not settings:
        yield
        return
    with _theme_lock:
        saved = (VIOLET, CALLOUT, SERIF, SANS, DECISIONS, SERIES[0])
        try:
            VIOLET = _rgb(settings.get("accent", ""), VIOLET)
            CALLOUT = _rgb(settings.get("accent_soft", ""), CALLOUT)
            SERIF = settings.get("heading_font") or SERIF
            SANS = settings.get("body_font") or SANS
            DECISIONS = bool(settings.get("decision_callouts", True))
            SERIES[0] = VIOLET
            yield
        finally:
            VIOLET, CALLOUT, SERIF, SANS, DECISIONS, SERIES[0] = saved


# ----------------------------------------------------------------------------------------------- drawing


def _text(s: Any, x: Emu, y: Emu, w: Emu, h: Emu, text: str, size: float = 12, bold: bool = False,
          color: RGBColor = TEXT, font: str | None = None, align: Any = PP_ALIGN.LEFT, anchor: Any = MSO_ANCHOR.TOP) -> Any:
    font = font or SANS
    box = s.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = text
    r.font.size, r.font.bold, r.font.name = Pt(size), bold, font
    r.font.color.rgb = color
    return box


def title_size(text: str, base: float, per_line: int) -> float:
    """A title is never cut: past ``per_line`` characters (at ``base`` points) the size steps down so it wraps to
    about two lines of its box, down to 60% of the base size."""
    n = len(text or "")
    if n <= per_line:
        return base
    if n <= per_line * 1.9:
        return round(base * 0.8, 1)
    return max(round(base * (per_line * 1.9 / n) ** 0.5 * 0.8, 1), round(base * 0.6, 1))


def _rect(s: Any, x: Emu, y: Emu, w: Emu, h: Emu, fill: RGBColor) -> Any:
    r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
    r.fill.solid()
    r.fill.fore_color.rgb = fill
    r.line.fill.background()
    r.shadow.inherit = False
    return r


class StoryDeck:
    def __init__(self, org: str, report: str, date_label: str, scope: str, synthetic: bool) -> None:
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = W, H
        self.blank = self.p.slide_layouts[6]
        self.org, self.report, self.date_label, self.scope, self.synthetic = org, report, date_label, scope, synthetic
        self.n = 0

    # frame of every content slide
    def slide(self, story: Story, sources: list[str] | None = None) -> Any:
        s = self.p.slides.add_slide(self.blank)
        self.n += 1
        _text(s, L, Inches(0.22), Inches(8), Inches(0.25), f"{self.org}  |  {self.report}", 8.5, True, INK)
        _rect(s, L, Inches(0.46), Inches(0.55), Emu(19050), VIOLET)
        _text(s, Inches(8.6), Inches(0.22), Inches(4.2), Inches(0.25), f"Report  |  {self.date_label}", 8.5, False, MUTED, align=PP_ALIGN.RIGHT)
        wraps = len(story.title or "") > 85  # a long title wraps to two lines: the subtitle moves down
        _text(s, L, Inches(0.62), CW, Inches(0.8 if wraps else 0.6), story.title, title_size(story.title, 25, 85), False, INK, SERIF)
        _text(s, L, Inches(1.36 if wraps else 1.18), CW, Inches(0.35), story.subtitle, 13, False, TEXT)
        _rect(s, L, Inches(7.02), CW, Emu(6350), LINE)
        src = "Source: " + ", ".join(sources) if sources else ""
        if self.synthetic:
            src = (src + " · " if src else "") + "synthetic demo data"
        _text(s, L, Inches(7.08), Inches(11.4), Inches(0.25), src, 7.5, False, MUTED)
        _text(s, Inches(12.2), Inches(7.08), Inches(0.6), Inches(0.25), str(self.n), 7.5, False, MUTED, align=PP_ALIGN.RIGHT)
        return s

    def takeaway(self, s: Any, text: str, y: Emu = Inches(6.45)) -> None:
        if text:
            _text(s, L, y, CW, Inches(0.4), text, 11, True, INK)

    def decision(self, s: Any, text: str, y: Emu = Inches(6.35)) -> None:
        if not DECISIONS:
            _text(s, L, y, CW, Inches(0.46), text, 10.5, True, VIOLET, anchor=MSO_ANCHOR.MIDDLE)
            return
        _rect(s, L, y, CW, Inches(0.46), CALLOUT)
        _rect(s, L, y, Emu(38100), Inches(0.46), VIOLET)
        _text(s, L + Inches(0.22), y, CW - Inches(0.3), Inches(0.46), text, 10.5, True, INK, anchor=MSO_ANCHOR.MIDDLE)

    def big(self, s: Any, x: Emu, y: Emu, value: str, label: str, note: str = "", note_color: RGBColor = MUTED) -> None:
        _text(s, x, y, Inches(2.9), Inches(0.6), value, 28, True, VIOLET)
        _text(s, x, y + Inches(0.62), Inches(2.9), Inches(0.25), label, 9.5, True, INK)
        if note:
            _text(s, x, y + Inches(0.86), Inches(2.9), Inches(0.25), note, 8.5, False, note_color)

    def table(self, s: Any, x: Emu, y: Emu, w: Emu, head: list[str], rows: list[list[str]], widths: list[float] | None = None,
              row_h: float = 0.3) -> Any:
        shp = s.shapes.add_table(len(rows) + 1, len(head), x, y, w, Inches(row_h) * (len(rows) + 1))
        tbl = shp.table
        if widths:
            tot = sum(widths)
            for j, wd in enumerate(widths):
                tbl.columns[j].width = Emu(int(w * wd / tot))
        for j, h in enumerate(head):
            self._cell(tbl.cell(0, j), h, INK, RGBColor(0xFF, 0xFF, 0xFF), True)
        for i, r in enumerate(rows):
            for j, v in enumerate(r):
                self._cell(tbl.cell(i + 1, j), v, ZEBRA if i % 2 else RGBColor(0xFF, 0xFF, 0xFF), INK, False)
        return tbl

    def _cell(self, cell: Any, text: str, fill: RGBColor, color: RGBColor, bold: bool) -> None:
        cell.text = text
        cell.margin_left = cell.margin_right = Inches(0.08)
        cell.margin_top = cell.margin_bottom = Inches(0.03)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        for p in cell.text_frame.paragraphs:
            for r in p.runs:
                r.font.size, r.font.name, r.font.bold = Pt(9.5), SANS, bold
                r.font.color.rgb = color
        cell.fill.solid()
        cell.fill.fore_color.rgb = fill

    def style(self, ch: Any, f: str | None, legend: bool) -> None:
        ch.has_legend = legend
        if legend:
            ch.legend.position = XL_LEGEND_POSITION.RIGHT
            ch.legend.include_in_layout = False
            ch.legend.font.size, ch.legend.font.name = Pt(8.5), SANS
        ch.font.size, ch.font.name = Pt(9), SANS
        va = ch.value_axis
        va.has_major_gridlines = True
        va.major_gridlines.format.line.color.rgb = RGBColor(0xEC, 0xEC, 0xF0)
        va.format.line.fill.background()
        va.tick_labels.number_format = {"money": '"$"#,##0.0,,"M"', "money2": '"$"#,##0.00', "pct": "0%", "pct2": "0.0%"}.get(f or "", "#,##0")
        va.tick_labels.number_format_is_linked = False
        ch.category_axis.format.line.color.rgb = LINE
        ch.category_axis.tick_labels.font.size = Pt(8.5)

    # slides
    def cover(self, title: str, dashboards: list[str], made: str, basis: str | None = None) -> None:
        s = self.p.slides.add_slide(self.blank)
        self.n += 1
        _rect(s, 0, 0, Inches(0.22), H, VIOLET)
        _text(s, Inches(0.9), Inches(0.6), Inches(11), Inches(0.3), self.org.upper(), 10, True, MUTED)
        _text(s, Inches(0.9), Inches(2.4), Inches(11.5), Inches(1.1), title, title_size(title, 40, 50), False, INK, SERIF)
        _text(s, Inches(0.9), Inches(3.55), Inches(11.5), Inches(0.5), f"{self.scope}  |  {self.date_label}", 16, False, TEXT)
        _text(s, Inches(0.9), Inches(4.2), Inches(11.5), Inches(0.9), "  ·  ".join(dashboards), 12, False, MUTED)
        _text(s, Inches(0.9), Inches(6.7), Inches(11.5), Inches(0.4),
              f"Made {made} " + (basis or "from the dashboards' own queries: every figure is a row of the data named on its slide.")
              + (" Synthetic demo data, not real operational information." if self.synthetic else ""), 9, False, MUTED)

    def summary(self, kpis: list[dict[str, Any]], question: str | None, story: Story | None = None) -> None:
        moves = kpi_moves(kpis)
        st = story or Story(kpi_sentence(moves[0]) if moves else "Summary", f"Headline figures | {self.scope}")
        s = self.slide(st)
        for i, m in enumerate(moves[:4]):
            unit = f" {m['unit']}" if m.get("unit") and m.get("format") not in ("money", "money2", "pct", "pct2") else ""
            pv = m["prev"]
            note = (f"{(m['value'] - pv) * 100:+.1f} pp from {fmt(pv, m.get('format'))}" if m.get("format") in ("pct", "pct2")
                    else f"{m['rel'] * 100:+.1f}% from {fmt(pv, m.get('format'))}")
            self.big(s, L + Inches(3.05) * i, Inches(1.7), fmt(m["value"], m.get("format")) + unit, m["label"], note, GOOD if m["good"] else BAD)
        _text(s, L, Inches(3.05), Inches(5.6), Inches(0.3), "WHAT MOVED", 9.5, True, INK)
        y = Inches(3.4)
        for m in moves[:5]:
            _text(s, L, y, Inches(5.6), Inches(0.3), kpi_sentence(m), 10.5, True, BAD if not m["good"] else GOOD)
            y += Inches(0.38)
        rows = []
        for m in moves[:9]:
            f = m.get("format")
            ch = f"{(m['value'] - m['prev']) * 100:+.1f} pp" if f in ("pct", "pct2") else f"{m['rel'] * 100:+.1f}%"
            rows.append([m["label"], fmt(m["value"], f), fmt(m["prev"], f), ch])
        self.table(s, Inches(6.5), Inches(3.05), Inches(6.28), ["Indicator", "This period", "Previous", "Change"], rows, [3, 2, 2, 1.6])
        if question:
            self.decision(s, f"QUESTION  |  {question}")
        elif st.takeaway:
            self.takeaway(s, st.takeaway)

    def section(self, title: str, question: str | None) -> None:
        s = self.p.slides.add_slide(self.blank)
        self.n += 1
        _rect(s, 0, 0, Inches(0.22), H, VIOLET)
        _text(s, Inches(0.9), Inches(2.7), Inches(11.5), Inches(0.9), title, 34, False, INK, SERIF)
        if question:
            _rect(s, Inches(0.9), Inches(3.75), Inches(11.4), Inches(0.5), CALLOUT)
            _rect(s, Inches(0.9), Inches(3.75), Emu(38100), Inches(0.5), VIOLET)
            _text(s, Inches(1.12), Inches(3.75), Inches(11.1), Inches(0.5), f"QUESTION  |  {question}", 12, True, INK, anchor=MSO_ANCHOR.MIDDLE)

    def tile(self, tile: dict[str, Any], story: Story) -> None:
        rows = tile.get("rows") or []
        t, f = SLIDE_AS.get(tile["type"], tile["type"]), tile.get("format")
        sources = [x.get("label") or x.get("table") for x in tile.get("source_labels") or []] or [str(x) for x in tile.get("sources") or []]
        s = self.slide(story, sources)
        if tile.get("error") or not rows:
            _text(s, L, Inches(2.6), CW, Inches(0.5), tile.get("error") or "No rows for this period.", 14, False, MUTED)
            return
        cx, cy, cw, chh = L, Inches(1.75), Inches(7.55), Inches(4.5)
        tx, tw = Inches(8.35), Inches(4.43)
        if t in ("line", "stacked"):
            xs = sorted({str(r["x"]) for r in rows})
            order = tile.get("order") or sorted({str(r["series"]) for r in rows})
            data = CategoryChartData()
            daily = is_daily(tile, xs)
            data.categories = [(short_day if daily else short_month)(x) for x in xs]
            series = {ser: {str(r["x"]): r["value"] for r in rows if str(r["series"]) == ser} for ser in order}
            for ser in order:
                data.add_series(ser, [float(series[ser][x]) if series[ser].get(x) is not None else None for x in xs])
            ch = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS if (t == "line" and len(xs) <= 18) else XL_CHART_TYPE.LINE if t == "line" else XL_CHART_TYPE.COLUMN_STACKED,
                                    cx, cy, cw, chh, data).chart
            self.style(ch, f, legend=len(order) > 1)
            if len(xs) > 16:
                # about six labels on the axis, however many points the series has
                skip = -(-len(xs) // 6)
                ax = ch.category_axis._element
                after = ax.find(qn("c:noMultiLvlLbl"))
                for tag in ("c:tickLblSkip", "c:tickMarkSkip"):  # the schema wants them before noMultiLvlLbl
                    el = ax.makeelement(qn(tag), {"val": str(skip)})
                    if after is not None:
                        after.addprevious(el)
                    else:
                        ax.append(el)
            for i, sr in enumerate(ch.series):
                c = SERIES[i % len(SERIES)]
                if t == "line":
                    sr.format.line.color.rgb, sr.format.line.width, sr.smooth = c, Pt(2.25 if i == 0 else 1.5), False
                    try:
                        sr.marker.format.fill.solid()
                        sr.marker.format.fill.fore_color.rgb = c
                        sr.marker.size = 5
                    except AttributeError:
                        pass
                else:
                    sr.format.fill.solid()
                    sr.format.fill.fore_color.rgb = c
            last6 = xs[-6:]
            show = order[:3]
            self.table(s, tx, cy, tw, ["Day" if daily else "Month", *show], [[(day if daily else month)(x), *[fmt(series[ser].get(x), f) for ser in show]] for x in last6],
                       [1.6] + [1.4] * len(show))
        elif t in ("bars", "pareto"):
            rs = sorted(rows, key=lambda r: float(r.get("value") or 0))
            data = CategoryChartData()
            data.categories = [str(r.get("label")) for r in rs]
            if t == "bars" and any(r.get("prev") is not None for r in rs):
                data.add_series("Previous period", [float(r.get("prev") or 0) for r in rs])
            data.add_series("This period", [float(r.get("value") or 0) for r in rs])
            ch = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, cx, cy, cw, chh, data).chart
            self.style(ch, f, legend=len(ch.series) > 1)
            for i, sr in enumerate(ch.series):
                sr.invert_if_negative = False
                sr.format.fill.solid()
                sr.format.fill.fore_color.rgb = GREYBAR if (len(ch.series) > 1 and i == 0) else VIOLET
            tot = sum(abs(float(r.get("value") or 0)) for r in rows) or 1
            body = []
            for r in sorted(rows, key=lambda r: -abs(float(r.get("value") or 0)))[:12]:
                v, p = r.get("value"), r.get("prev")
                change = signed(float(v) - float(p), f) if isinstance(v, (int, float)) and isinstance(p, (int, float)) else f"{abs(float(v or 0)) / tot * 100:.1f}%"
                body.append([str(r.get("label")), fmt(v, f), change])
            self.table(s, tx, cy, tw, ["", "Value", "Change" if t == "bars" and any(r.get("prev") is not None for r in rows) else "Share"], body, [2.4, 1.4, 1.2])
        elif t == "waterfall":
            data = CategoryChartData()
            data.categories = [str(r.get("step") or r.get("label")) for r in rows]
            base, tot, up, down, run = [], [], [], [], 0.0
            for r in rows:
                v = float(r["value"] or 0)
                if r.get("kind") in ("start", "end"):
                    base.append(0.0), tot.append(v), up.append(0.0), down.append(0.0)
                    run = v
                else:
                    base.append(min(run, run + v)), tot.append(0.0), up.append(max(v, 0.0)), down.append(max(-v, 0.0))
                    run += v
            for nm, vals in (("base", base), ("Total", tot), ("Increase", up), ("Decrease", down)):
                data.add_series(nm, vals)
            ch = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_STACKED, cx, cy, cw, chh, data).chart
            self.style(ch, f, legend=False)
            for sr, c in zip(ch.series, (None, INK, GOOD, BAD)):
                if c is None:
                    sr.format.fill.background()
                    sr.format.line.fill.background()
                else:
                    sr.format.fill.solid()
                    sr.format.fill.fore_color.rgb = c
            lows = [b for b, x in zip(base, tot) if x == 0] + [x for x in tot if x]
            if lows:
                ch.value_axis.minimum_scale = min(lows) * 0.92
            ch.plots[0].gap_width = 60
            self.table(s, tx, cy, tw, ["Step", "Effect"], [[str(r.get("step") or r.get("label")), fmt(r["value"], f) if r.get("kind") in ("start", "end") else signed(float(r["value"] or 0), f)] for r in rows][:12], [2.6, 1.4])
        elif t == "heatmap":
            rws = sorted({str(r["row"]) for r in rows})
            cls = sorted({str(r["col"]) for r in rows})[-12:]
            vals = {(str(r["row"]), str(r["col"])): r["value"] for r in rows}
            nums = [float(v) for v in vals.values() if v is not None]
            lo, hi = (min(nums), max(nums)) if nums else (0, 1)
            tbl = self.table(s, L, cy, CW, ["", *[short_month(c) for c in cls]], [[rr, *[fmt(vals.get((rr, c)), f) for c in cls]] for rr in rws], [2.2] + [1] * len(cls))
            for i, rr in enumerate(rws):
                for j, c in enumerate(cls):
                    v = vals.get((rr, c))
                    if v is None or hi <= lo:
                        continue
                    k = (float(v) - lo) / (hi - lo)
                    if tile.get("better") == "down":
                        k = 1 - k
                    cell = tbl.cell(i + 1, j + 1)
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = RGBColor(int(255 - 165 * k), int(240 - 200 * k), int(252 - 30 * k))
                    for p in cell.text_frame.paragraphs:
                        for run in p.runs:
                            run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF) if k > 0.6 else INK
        elif t in ("donut", "radar"):
            rs = [r for r in rows if isinstance(r.get("value"), (int, float))]
            tot = sum(float(r["value"]) for r in rs) or 1
            data = CategoryChartData()
            data.categories = [str(r.get("label")) for r in rs]
            data.add_series("This period", [float(r["value"]) for r in rs])
            kind = XL_CHART_TYPE.DOUGHNUT if t == "donut" else (XL_CHART_TYPE.RADAR_FILLED if 3 <= len(rs) <= 8 else XL_CHART_TYPE.BAR_CLUSTERED)
            ch = s.shapes.add_chart(kind, cx, cy, cw, chh, data).chart
            ch.font.size, ch.font.name = Pt(9), SANS
            if t == "donut":
                ch.has_legend = True
                ch.legend.position = XL_LEGEND_POSITION.RIGHT
                ch.legend.include_in_layout = False
                ch.legend.font.size, ch.legend.font.name = Pt(9), SANS
                stage = [LAVENDER, VIOLET, INK]
                for i, pnt in enumerate(ch.plots[0].series[0].points):
                    pnt.format.fill.solid()
                    pnt.format.fill.fore_color.rgb = (stage if len(rs) <= 3 else SERIES)[i % (3 if len(rs) <= 3 else len(SERIES))]
            else:
                ch.has_legend = False
                sr = ch.plots[0].series[0]
                sr.format.fill.solid()
                sr.format.fill.fore_color.rgb = VIOLET
                sr.format.line.color.rgb = VIOLET
            has_prev = any(isinstance(r.get("prev"), (int, float)) for r in rs)
            body = []
            for r in sorted(rs, key=lambda r: -float(r["value"]))[:12]:
                line = [str(r.get("label")), fmt(r["value"], f), f"{float(r['value']) / tot * 100:.1f}%"]
                if has_prev:
                    line.append(signed(float(r["value"]) - float(r["prev"]), f) if isinstance(r.get("prev"), (int, float)) else "—")
                body.append(line)
            self.table(s, tx, cy, tw, ["", "Value", "Share", *(["Change"] if has_prev else [])], body, [2.2, 1.3, 1, *([1.2] if has_prev else [])])
        elif t == "pairbars":
            names = (tile.get("series") or []) + ["A", "B"]
            data = CategoryChartData()
            data.categories = [str(r.get("label")) for r in reversed(rows)]
            data.add_series(names[0], [float(r.get("a") or 0) for r in reversed(rows)])
            data.add_series(names[1], [float(r.get("b") or 0) for r in reversed(rows)])
            ch = s.shapes.add_chart(XL_CHART_TYPE.BAR_STACKED, cx, cy, cw, chh, data).chart
            self.style(ch, f, legend=True)
            for sr, c in zip(ch.series, (VIOLET, INK)):
                sr.format.fill.solid()
                sr.format.fill.fore_color.rgb = c
            ch.plots[0].gap_width = 60
            has_prev = any(r.get("a_prev") is not None or r.get("b_prev") is not None for r in rows)
            body = []
            for r in rows[:12]:
                a, b = float(r.get("a") or 0), float(r.get("b") or 0)
                line = [str(r.get("label")), fmt(a, f), fmt(b, f), fmt(a + b, f)]
                if has_prev:
                    line.append(signed(a + b - float(r.get("a_prev") or 0) - float(r.get("b_prev") or 0), f))
                body.append(line)
            self.table(s, tx, cy, tw, ["", names[0], names[1], "Total", *(["Change"] if has_prev else [])], body,
                       [2, 1.1, 1.1, 1.1, *([1.1] if has_prev else [])])
        elif t == "kpis":
            # the headline figures as a reader sees them: never the tile's own settings (format, better, metric id)
            body = []
            for r in rows:
                rf = r.get("format")
                unit = f" {r['unit']}" if r.get("unit") and rf not in ("money", "money2", "pct", "pct2") else ""
                v, p = r.get("value"), r.get("prev")
                if isinstance(v, (int, float)) and isinstance(p, (int, float)):
                    if rf in ("pct", "pct2"):
                        change = f"{(v - p) * 100:+.1f} pp".replace("-", "−")
                    else:
                        change = signed(v - p, rf)
                else:
                    change = "—"
                body.append([str(r.get("label") or ""), fmt(v, rf) + unit, fmt(p, rf) + (unit if p is not None else ""), change, str(r.get("how") or "")])
            self.table(s, L, cy, CW, ["Indicator", "This period", "Previous", "Change", "How it is measured"], body, [2.4, 1.6, 1.6, 1.4, 3.2])
        else:
            if t == "table" and tile.get("columns"):
                cols = tile["columns"]
            elif t == "balance":
                cols = [{"key": "source", "label": "From"}, {"key": "target", "label": "To"}, {"key": "value", "label": "Volume", "format": f}]
            elif t == "events":
                cols = [{"key": "date", "label": "Date"}, {"key": "title", "label": "Event"}, {"key": "detail", "label": "Detail"}]
            else:
                cols = [{"key": k, "label": k.replace("_", " ").capitalize()} for k in rows[0].keys()]
            shown = rows[:13]
            body = [[fmt(r.get(c["key"]), c.get("format")) if c.get("format") or (isinstance(r.get(c["key"]), (int, float)) and not isinstance(r.get(c["key"]), bool))
                     else ("" if r.get(c["key"]) is None else str(r.get(c["key"]))) for c in cols] for r in shown]
            head = [c.get("label", c["key"]) + (f" ({c['unit']})" if c.get("unit") else "") for c in cols]
            widths = [3 if t == "events" and c["key"] == "detail" else 1.4 for c in cols]
            self.table(s, L, cy, CW, head, body, widths)
            if len(rows) > len(shown):
                _text(s, L, Inches(6.15), CW, Inches(0.25), f"First {len(shown)} of {len(rows)} rows.", 8.5, False, MUTED)
        self.takeaway(s, story.takeaway)

    def forecast(self, tile: dict[str, Any], story: Story) -> None:
        d = tile.get("data") or {}
        s = self.slide(story)
        vals, hist = d.get("values") or [], (d.get("history") or [])[-12:]
        if not vals:
            _text(s, L, Inches(2.6), CW, Inches(0.5), "This forecast is no longer approved.", 14, False, MUTED)
            return
        data = CategoryChartData()
        data.categories = [short_month(h["period"]) for h in hist] + [short_month(v["date"]) for v in vals]
        data.add_series("Actual", [h["value"] for h in hist] + [None] * len(vals))
        data.add_series("Forecast", [None] * (len(hist) - 1) + ([hist[-1]["value"]] if hist else []) + [v["value"] for v in vals])
        data.add_series("80% low", [None] * len(hist) + [v.get("lo80") for v in vals])
        data.add_series("80% high", [None] * len(hist) + [v.get("hi80") for v in vals])
        ch = s.shapes.add_chart(XL_CHART_TYPE.LINE, L, Inches(1.75), Inches(7.55), Inches(4.5), data).chart
        self.style(ch, None, legend=True)
        from pptx.enum.dml import MSO_LINE_DASH_STYLE

        for sr, c, wd, dash in zip(ch.series, (INK, VIOLET, LAVENDER, LAVENDER), (2.25, 2.25, 1, 1), (False, True, True, True)):
            sr.format.line.color.rgb, sr.format.line.width, sr.smooth = c, Pt(wd), False
            if dash:
                sr.format.line.dash_style = MSO_LINE_DASH_STYLE.DASH
        self.table(s, Inches(8.35), Inches(1.75), Inches(4.43), ["Month", "Expected", "80% range"],
                   [[month(v["date"]), fmt(v["value"]), "—" if v.get("lo80") is None else f"{fmt(v['lo80'])} – {fmt(v['hi80'])}"] for v in vals], [1.4, 1.2, 1.8])
        self.decision(s, f"AI FORECAST  |  {d.get('name', '')} {d.get('version', '')} · {d.get('engine', '')} · approved model · data to {month(d.get('as_of'))}")

    def bytes(self) -> bytes:
        buf = io.BytesIO()
        self.p.save(buf)
        return buf.getvalue()


def grounded(text: str, facts: list[str], extra: set[str] | None = None) -> bool:
    """Every figure in the text is a figure of the facts (same value, unit, scale and direction; display rounding
    allowed), so a rewrite cannot invent figures. ``extra`` holds further allowed figures as written."""
    from auto_ontology.server import grounding  # noqa: PLC0415

    return grounding.grounded(text, "\n".join(list(facts or []) + sorted(extra or set())))


def made_now() -> str:
    return datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC")
