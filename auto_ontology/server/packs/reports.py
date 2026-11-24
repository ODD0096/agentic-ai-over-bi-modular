"""PowerPoint export of dashboards and weekly reports, for dashboard-pack organisations.

Fast and grounded by construction: the deck is drawn straight from each tile's rows (the same read-only queries the
dashboard runs) as native PowerPoint charts and tables, with no model in between, so it builds in a second or two
and every figure is a row of a query whose sources are named on the slide. A report schedule makes the same deck
every week for the dashboards a person picks; each run is stored and can be downloaded from Reports. Outbound delivery
is not part of this module (decks are kept in the platform).

Every scheduled week is a run row (pack_report_run, one per schedule and due time), written in the same transaction
that moves the schedule to its next week, so a restart can neither skip nor double a week. A run that fails is tried
again after a growing wait (REPORT_RETRY_BASE_S, doubling) up to REPORT_MAX_ATTEMPTS times and then stays 'failed' with
its error; Reports shows each schedule's last run and its state. A run holds a lease while it is made; a process that
stops mid-run leaves a lapsed lease the next pass takes over.
"""

from __future__ import annotations

import logging
import os
import threading
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal
from zoneinfo import ZoneInfo

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt

from auto_ontology.server import advisory_locks, tenancy

from . import dashboards as D
from . import deck as DK

logger = logging.getLogger(__name__)
router = APIRouter()

INK = RGBColor(0x1D, 0x1D, 0x1F)
MUTED = RGBColor(0x86, 0x86, 0x8B)
VIOLET = RGBColor(0x5A, 0x00, 0xDB)
LAVENDER = RGBColor(0xB9, 0xA3, 0xF0)
ORANGE = RGBColor(0xE0, 0x76, 0x1F)
GREEN = RGBColor(0x24, 0x8A, 0x3D)
RED = RGBColor(0xD7, 0x00, 0x15)
CARD = RGBColor(0xF5, 0xF5, 0xF7)
PALETTE = [VIOLET, INK, LAVENDER, ORANGE, RGBColor(0x0B, 0x6B, 0xCB), GREEN, RGBColor(0x8A, 0x6D, 0x00), RGBColor(0xB4, 0x23, 0x18)]
FONT = "Arial"  # present on every machine that opens the deck
W, H = Inches(13.333), Inches(7.5)


# ----------------------------------------------------------------------------------------------- formatting


def fmt(v: Any, f: str | None) -> str:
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
        a = abs(x)
        s = "−" if x < 0 else ""
        if a >= 1e9:
            return f"{s}${a / 1e9:.1f}B"
        if a >= 1e6:
            return f"{s}${a / 1e6:.1f}M"
        if a >= 1e3 and f == "money":
            return f"{s}${a / 1e3:.1f}K"
        return f"{s}${a:,.2f}" if f == "money2" else f"{s}${a:,.0f}"
    if f == "number1":
        return f"{x:,.1f}"
    if f == "number2":
        return f"{x:,.2f}"
    if x == int(x) or abs(x) >= 100:
        return f"{x:,.0f}"
    return f"{x:,.2f}"


def month_label(x: Any) -> str:
    try:
        return datetime.fromisoformat(str(x)[:10]).strftime("%b %y")
    except ValueError:
        return str(x)


def _text(slide: Any, left: Emu, top: Emu, width: Emu, height: Emu, text: str, size: int = 12, bold: bool = False,
          color: RGBColor = INK, align: Any = PP_ALIGN.LEFT) -> Any:
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = text
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.name = FONT
    r.font.color.rgb = color
    return box


# ----------------------------------------------------------------------------------------------- slides


SKILLS: dict[str, dict[str, str]] = {
    "board": {"name": "Board pack", "text": "Write like a consulting board pack: every title is a full sentence that states the "
              "main finding (the 'so what'), the takeaway says what it means and what to look at next. Formal, short."},
    "operations": {"name": "Operations weekly", "text": "Plain, factual weekly operations note: titles say what changed and "
                   "where; takeaways point at the site, field or asset to follow up. No adjectives."},
    "cfo": {"name": "CFO brief", "text": "Finance lens: lead with revenue, cost and margin effects; explain movements in money "
            "terms; takeaways name the driver and its size."},
    "hse": {"name": "Safety and environment brief", "text": "Safety first: lead with incidents, rates against target and "
            "emissions; neutral tone; takeaways name the next control to check."},
}


class _Line(BaseModel):
    i: int
    title: str = Field(description="Action title, one sentence, at most 14 words")
    takeaway: str = Field(description="One short sentence")


class _Narrative(BaseModel):
    slides: list[_Line]


def narrate(stories: list[Any], instruction: str) -> int:
    """Rewrite titles and takeaways in the requested style, in one model call. A rewrite is kept only when every
    figure in it is in that slide's facts; otherwise the computed text stays. Returns how many slides were rewritten."""
    if not instruction or not stories:
        return 0
    try:
        from langchain_core.messages import HumanMessage, SystemMessage

        from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output

        payload = "\n".join(f"[{i}] title: {st.title} | takeaway: {st.takeaway} | facts: {' / '.join(st.facts)}" for i, st in enumerate(stories))
        msg = [SystemMessage(content="You rewrite the titles and takeaways of report slides. Use ONLY the figures in each "
                                     "slide's facts, exactly as written; never add a number, a cause or a recommendation "
                                     "the facts do not support. Style: " + instruction),
               HumanMessage(content=payload)]
        out = invoke_with_structured_output(get_llm_client(max_tokens=4096), msg, _Narrative)
    except Exception as exc:  # noqa: BLE001 — the computed storyline stands on its own
        logger.info("Narrative pass skipped: %s", exc)
        return 0
    done = 0
    for ln in (out.slides if out else []):
        if 0 <= ln.i < len(stories):
            st = stories[ln.i]
            if DK.grounded(f"{ln.title} {ln.takeaway}", st.facts + [st.title, st.takeaway, st.subtitle]):
                st.title, st.takeaway = ln.title.strip(), ln.takeaway.strip()
                done += 1
    return done


def build_deck(tenant: tenancy.Tenant, dashboard_ids: list[str], period: str | None, division: str | dict[str, str],
               title: str | None = None,
               uid: str | None = None, instruction: str | None = None) -> tuple[bytes, int]:
    """The PowerPoint tool: the deck in the organisation's format skill, its words in the content skill the person chose
    (a report skill or prompt) or else the one the organisation set for the tool (Admin → Tools)."""
    from . import library  # noqa: PLC0415

    if not instruction:
        instruction = library.content_for(tenant.tenant_id, "powerpoint") or None
    with DK.theme(library.format_for(tenant.tenant_id, "powerpoint")):
        return _build_deck(tenant, dashboard_ids, period, division, title, uid, instruction)


def _rendered(tenant: tenancy.Tenant, dashboard_ids: list[str], period: str | None, division: str | dict[str, str],
              uid: str | None) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, str], str]:
    """The pack, the rendered dashboards (curated ids and a person's own as "mine:<id>"; none = all) and the filters."""
    from . import custom

    pack = D.pack_for(tenant)
    known = {d["id"]: d for d in D.visible_dashboards(tenant, pack, uid)}
    period = period if period in {p["value"] for p in D.pack_periods(pack)} else D.default_period(pack)
    # the filters: every filter of the pack (a dict), or a stored schedule's division
    filters = ({k: v for k, v in division.items() if v and v != "all"} if isinstance(division, dict)
               else ({"division": division} if division and division != "all" else {}))
    outs = []
    for i in dashboard_ids:
        if i in known:
            outs.append(D.dashboard(tenant, i, period, filters, uid))
        elif i.startswith("mine:") and uid and i[5:].isdigit():
            outs.append(custom.render_dashboard(tenant, uid, int(i[5:]), period, filters))
    if not outs:
        outs = [D.dashboard(tenant, d["id"], period, filters, uid) for d in known.values()]
    return pack, outs, filters, period


def _cell(v: Any) -> Any:
    """A row value as a table cell: numbers stay numbers, dates and the rest become text, nested values are left out."""
    if v is None or isinstance(v, (int, float, str)) and not isinstance(v, bool):
        return v
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if isinstance(v, bool):
        return "yes" if v else "no"
    return None


def tile_table(tile: dict[str, Any]) -> tuple[list[str], list[list[Any]]]:
    """A tile's own rows as columns and cells, exactly as the dashboard query returned them (no figure is computed)."""
    rows = [r for r in tile.get("rows") or [] if isinstance(r, dict)]
    cols: list[str] = []
    for r in rows:
        for k, v in r.items():
            if k not in cols and not isinstance(v, (dict, list)):
                cols.append(k)
    return cols, [[_cell(r.get(c)) for c in cols] for r in rows]


def dashboard_tables(tenant: tenancy.Tenant, dashboard_ids: list[str], period: str | None,
                     division: str | dict[str, str], uid: str | None) -> dict[str, Any]:
    """The rows behind the dashboards, for the PDF and Excel exports: per dashboard its tiles' rows, and the as-of
    date and scope the figures are for."""
    pack, outs, filters, period = _rendered(tenant, dashboard_ids, period, division, uid)
    w = outs[0].get("windows") or {}
    window = f"{_d(w.get('cur_start'))} – {_d(w.get('cur_end'))}" if w.get("cur_start") else D.period_label(pack, period)
    compare = f"compared with {_d(w.get('prev_start'))} – {_d(w.get('prev_end'))}" if w.get("prev_start") else ""
    return {
        "organisation": tenant.display_name,
        "as_of": (w.get("cur_end") or "")[:10] or None,
        "scope": " | ".join(x for x in (window, compare, ", ".join(filters.values())) if x),
        "dashboards": [{"title": o["title"], "tiles": [
            {"title": t.get("title") or "Headline figures", "columns": c, "rows": r}
            for t in o["tiles"] for c, r in [tile_table(t)] if c]} for o in outs],
    }


def to_xlsx(doc: dict[str, Any]) -> bytes:
    """One sheet per dashboard: a header with the organisation, scope and as-of date, then each tile's rows."""
    import io  # noqa: PLC0415
    import re  # noqa: PLC0415

    import xlsxwriter  # noqa: PLC0415 — a dependency of python-pptx, always present

    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"in_memory": True})
    bold = wb.add_format({"bold": True})
    head = wb.add_format({"bold": True, "bg_color": "#1C1C1F", "font_color": "#FFFFFF"})
    used: set[str] = set()
    for d in doc["dashboards"] or [{"title": "Report", "tiles": []}]:
        name = re.sub(r"[\[\]:*?/\\]", "", d["title"])[:28] or "Sheet"
        base, n = name, 2
        while name.lower() in used:
            name, n = f"{base[:25]} {n}", n + 1
        used.add(name.lower())
        ws = wb.add_worksheet(name)
        ws.write(0, 0, f"{doc['organisation']} · {d['title']}", bold)
        ws.write(1, 0, f"Data as of {doc['as_of'] or 'not stated'} · {doc['scope']}")
        ws.write(2, 0, "Not reviewed: exported straight from the dashboard rows.")
        r = 4
        for t in d["tiles"]:
            ws.write(r, 0, t["title"], bold)
            r += 1
            for j, c in enumerate(t["columns"]):
                ws.write(r, j, c, head)
            for row in t["rows"]:
                r += 1
                for j, v in enumerate(row):
                    ws.write(r, j, v)
            r += 2
        ws.set_column(0, 12, 18)
    wb.close()
    return buf.getvalue()


def to_pdf(doc: dict[str, Any]) -> bytes:
    """The same rows as a PDF, drawn by the chat export's PDF writer (standard library only)."""
    from auto_ontology.server.chat import export_render as ER  # noqa: PLC0415

    blocks: list[Any] = [("org", doc["organisation"]), ("title", " · ".join(d["title"] for d in doc["dashboards"]) or "Report"),
                         ("subtitle", f"Data as of {doc['as_of'] or 'not stated'} · {doc['scope']}"),
                         ("note", "Not reviewed: exported straight from the dashboard rows.")]
    for d in doc["dashboards"]:
        blocks.append(("h", d["title"]))
        for t in d["tiles"]:
            blocks.append(("table", ER.Table(t["columns"], t["rows"][:200], caption=t["title"], total_rows=len(t["rows"]))))
    return ER.to_pdf(blocks, f"{doc['organisation']} · data as of {doc['as_of'] or 'not stated'}")


def _build_deck(tenant: tenancy.Tenant, dashboard_ids: list[str], period: str | None, division: str | dict[str, str],
                title: str | None = None,
                uid: str | None = None, instruction: str | None = None) -> tuple[bytes, int]:
    """A storyline deck for the given dashboards (curated ids and a person's own as "mine:<id>"), from their own
    queries. With an instruction (a skill or prompt), titles and takeaways are rewritten in that style, grounded."""
    pack, outs, filters, period = _rendered(tenant, dashboard_ids, period, division, uid)
    w = outs[0].get("windows") or {}
    window = f"{_d(w.get('cur_start'))} – {_d(w.get('cur_end'))}" if w.get("cur_start") else D.period_label(pack, period)
    compare = f"compared with {_d(w.get('prev_start'))} – {_d(w.get('prev_end'))}" if w.get("prev_start") else ""
    div_label = "all " + "/".join(f["label"].lower() for f in pack.get("filters", [])) if not filters else ", ".join(filters.values())
    scope = f"{window} | {div_label}"
    report = title or (outs[0]["title"] if len(outs) == 1 else "Dashboard report")
    deck = DK.StoryDeck(tenant.display_name, report, _d(w.get("cur_end")) or date.today().strftime("%d %b %Y"), scope, tenant.synthetic)
    # the plan: (kind, payload, story) per slide, so one narrative pass can rewrite all of them
    plan: list[tuple[str, Any, Any]] = []
    first_kpis = next((t for o in outs for t in o["tiles"] if t["type"] == "kpis" and t.get("rows")), None)
    if first_kpis:
        moves = DK.kpi_moves(first_kpis["rows"])
        st = DK.Story(DK.kpi_sentence(moves[0]) if moves else "Summary", f"Executive summary | {scope}" + (f" | {compare}" if compare else ""),
                      "", [DK.kpi_sentence(m) for m in moves])
        plan.append(("summary", (first_kpis["rows"], outs[0].get("question")), st))
    for o in outs:
        if len(outs) > 1:
            plan.append(("section", (o["title"], o.get("question")), None))
        for tile in o["tiles"]:
            if tile is first_kpis:
                continue
            if tile.get("source") == "forecast" or tile.get("type") == "forecast":
                dd = tile.get("data") or {}
                vals = dd.get("values") or []
                last = vals[-1] if vals else None
                t_ = f"{dd.get('name', 'Forecast')}: {DK.fmt(last['value'])} expected in {DK.month(last['date'])}" if last else (tile.get("title") or "Forecast")
                plan.append(("forecast", tile, DK.Story(t_, f"{tile.get('title') or dd.get('name', '')} | AI forecast | {scope}", "", [t_])))
            else:
                plan.append(("tile", tile, DK.story_for(tile, scope)))
    if instruction:
        from auto_ontology.server import agents_registry, ai_budget  # noqa: PLC0415

        mods = {o.get("module") for o in outs}
        with ai_budget.for_tenant(tenant.tenant_id, "deck", agent=(agents_registry.module_agent_id(
                next(iter(mods)), "deck") if len(mods) == 1 else None) or "report_writer"):
            narrate([p[2] for p in plan if p[2] is not None], instruction)
    deck.cover(report, [o["title"] for o in outs], DK.made_now())
    for kind, payload, st in plan:
        if kind == "summary":
            deck.summary(payload[0], payload[1], st)
        elif kind == "section":
            deck.section(*payload)
        elif kind == "forecast":
            deck.forecast(payload, st)
        else:
            deck.tile(payload, st)
    return deck.bytes(), deck.n


def _d(iso: str | None) -> str:
    return date.fromisoformat(iso[:10]).strftime("%d %b %Y") if iso else ""


def _filename(title: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in " -_" else "" for ch in title).strip().replace(" ", "-") or "report"
    return f"{safe}-{date.today().isoformat()}.pptx"


PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


# ----------------------------------------------------------------------------------------------- weekly report schedules

DDL = """
CREATE TABLE IF NOT EXISTS pack_report_schedule (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, owner_id text NOT NULL, title text NOT NULL,
    dashboards jsonb NOT NULL, period text NOT NULL DEFAULT 'quarter', division text NOT NULL DEFAULT 'all',
    weekday int NOT NULL, hour int NOT NULL, tz text NOT NULL DEFAULT 'UTC', enabled boolean NOT NULL DEFAULT true,
    next_run_at timestamptz NOT NULL, last_run_at timestamptz, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS pack_report_file (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, owner_id text NOT NULL, schedule_id bigint REFERENCES pack_report_schedule(id) ON DELETE SET NULL,
    title text NOT NULL, dashboards jsonb NOT NULL, period text NOT NULL, slides int NOT NULL, size int NOT NULL, ms int NOT NULL,
    trigger text NOT NULL, body bytea NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS pack_report_file_owner ON pack_report_file (tenant_id, owner_id, created_at DESC);
ALTER TABLE pack_report_schedule ADD COLUMN IF NOT EXISTS style text;
-- every filter of the pack (e.g. region and product), not only division
ALTER TABLE pack_report_schedule ADD COLUMN IF NOT EXISTS filters jsonb;
-- who writes the weekly deck: Opus 5.5 (default) or SlidePoise; the instant deck is never delivered (owner, 19 Nov 2026)
ALTER TABLE pack_report_schedule ADD COLUMN IF NOT EXISTS engine text NOT NULL DEFAULT 'opus';
ALTER TABLE pack_report_schedule ADD COLUMN IF NOT EXISTS slides int NOT NULL DEFAULT 10;
CREATE TABLE IF NOT EXISTS pack_report_prompt (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, owner_id text NOT NULL, name text NOT NULL, text text NOT NULL,
    shared boolean NOT NULL DEFAULT false, created_at timestamptz NOT NULL DEFAULT now());
-- every scheduled week: its state, attempts and error (one row per schedule and due time)
CREATE TABLE IF NOT EXISTS pack_report_run (
    id bigserial PRIMARY KEY, schedule_id bigint NOT NULL REFERENCES pack_report_schedule(id) ON DELETE CASCADE,
    tenant_id text NOT NULL, owner_id text NOT NULL, due_at timestamptz NOT NULL,
    status text NOT NULL DEFAULT 'queued', attempts int NOT NULL DEFAULT 0,
    next_attempt_at timestamptz NOT NULL DEFAULT now(), lease_until timestamptz, file_id bigint, error text,
    created_at timestamptz NOT NULL DEFAULT now(), started_at timestamptz, finished_at timestamptz,
    UNIQUE (schedule_id, due_at));
CREATE INDEX IF NOT EXISTS pack_report_run_next ON pack_report_run (status, next_attempt_at);
CREATE INDEX IF NOT EXISTS pack_report_run_owner ON pack_report_run (tenant_id, owner_id, due_at DESC);
"""
_ready = False
LOCK_KEY = advisory_locks.PACK_REPORTS
TICK = 60
MAX_ATTEMPTS = int(os.environ.get("REPORT_MAX_ATTEMPTS", "4"))
RETRY_BASE_S = int(os.environ.get("REPORT_RETRY_BASE_S", "300"))
RETRY_MAX_S = int(os.environ.get("REPORT_RETRY_MAX_S", "21600"))
LEASE_S = int(os.environ.get("REPORT_LEASE_S", "900"))
_stop = threading.Event()
_thread: threading.Thread | None = None


def _conn() -> psycopg.Connection:
    from psycopg.rows import dict_row

    return psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True, row_factory=dict_row)


def _ensure() -> None:
    global _ready
    if not _ready:
        with _conn() as c:
            c.execute(DDL)
        _ready = True


def next_run(weekday: int, hour: int, tz: str, after: datetime) -> datetime:
    """The next weekday (0 = Monday) at the hour, in the schedule's time zone, strictly after `after`."""
    try:
        z = ZoneInfo(tz)
    except Exception:  # noqa: BLE001
        z = ZoneInfo("UTC")
    local = after.astimezone(z)
    cand = local.replace(hour=hour, minute=0, second=0, microsecond=0) + timedelta(days=(weekday - local.weekday()) % 7)
    if cand <= local:
        cand += timedelta(days=7)
    return cand.astimezone(timezone.utc)


def _store(tenant: tenancy.Tenant, owner: str, title: str, ids: list[str], period: str, division: str | dict[str, str], trigger: str,
           schedule_id: int | None, style: str | None = None, run_id: int | None = None, engine: str = "opus",
           slides: int = 10) -> dict[str, Any]:
    """Ask the agent for this week's deck (Opus 5.5 or SlidePoise); it lands under Reports when it is ready. The instant
    deck is only the agent's source material and is never delivered (owner, 19 Nov 2026). With a run, the run is done
    once the deck is queued."""
    from . import designed  # noqa: PLC0415

    filters = division if isinstance(division, dict) else ({"division": division} if division and division != "all" else {})
    body = designed.DesignRequest(dashboards=ids, period=period, title=title, style=style, filters=filters,
                                  engine=engine if engine in ("opus", "slidepoise") else "opus", slides=slides)
    row = designed.request_deck(tenant, owner, body)
    if run_id is not None:
        with _conn() as c:
            c.execute("UPDATE pack_report_run SET status='done', error=NULL, finished_at=now(), lease_until=NULL WHERE id=%s",
                      (run_id,))
    return {**row, "queued": True, "engine": body.engine, "schedule_id": schedule_id, "trigger": trigger}


def instruction_for(tenant_id: str, owner: str, style: str | None) -> str | None:
    """A skill key or "prompt:<id>" (the person's own or a shared prompt of the organisation) as the narrative instruction."""
    if not style:
        return None
    if style in SKILLS:
        return SKILLS[style]["text"]
    if style.startswith("prompt:") and style[7:].isdigit():
        with _conn() as c:
            row = c.execute("SELECT text FROM pack_report_prompt WHERE id=%s AND tenant_id=%s AND (owner_id=%s OR shared)",
                            (int(style[7:]), tenant_id, owner)).fetchone()
        return row["text"] if row else None
    return None


def backoff_seconds(attempts: int) -> int:
    """The wait after `attempts` failed attempts before the next one."""
    return int(min(RETRY_MAX_S, RETRY_BASE_S * 2 ** max(0, attempts - 1)))


def queue_due(now: datetime | None = None) -> int:
    """Every due schedule gets its week's run row and moves to its next week, in one transaction per pass."""
    from psycopg.rows import dict_row  # noqa: PLC0415

    now = now or datetime.now(timezone.utc)
    queued = 0
    with psycopg.connect(tenancy._dsn(tenancy.DB), row_factory=dict_row) as c:  # noqa: SLF001
        for s in c.execute("SELECT * FROM pack_report_schedule WHERE enabled AND next_run_at <= %s ORDER BY next_run_at "
                           "FOR UPDATE SKIP LOCKED", (now,)).fetchall():
            r = c.execute("""INSERT INTO pack_report_run (schedule_id, tenant_id, owner_id, due_at) VALUES (%s,%s,%s,%s)
                             ON CONFLICT (schedule_id, due_at) DO NOTHING RETURNING id""",
                          (s["id"], s["tenant_id"], s["owner_id"], s["next_run_at"])).fetchone()
            queued += int(bool(r))
            c.execute("UPDATE pack_report_schedule SET last_run_at=%s, next_run_at=%s WHERE id=%s",
                      (now, next_run(s["weekday"], s["hour"], s["tz"], now), s["id"]))
    return queued


def _claim(c: psycopg.Connection) -> dict[str, Any] | None:
    """The next run to make: a queued one whose wait is over, or one whose lease lapsed (its process stopped)."""
    c.execute(f"""UPDATE pack_report_run SET status='failed', finished_at=now(), lease_until=NULL,
                      error=coalesce(error || ' · ', '') || 'Stopped while it was being made, ' || attempts || ' times'
                  WHERE status='running' AND lease_until < now() AND attempts >= {MAX_ATTEMPTS}""")
    return c.execute(f"""UPDATE pack_report_run SET status='running', attempts=attempts+1, started_at=now(),
                             lease_until=now() + interval '{LEASE_S} seconds'
                         WHERE id = (SELECT id FROM pack_report_run
                                     WHERE (status='queued' AND next_attempt_at <= now()) OR (status='running' AND lease_until < now())
                                     ORDER BY next_attempt_at FOR UPDATE SKIP LOCKED LIMIT 1)
                         RETURNING *""").fetchone()


def make_run(run: dict[str, Any]) -> str:
    """Make one claimed run: done, queued again after a backoff, or failed for good (with its error)."""
    with _conn() as c:
        s = c.execute("SELECT * FROM pack_report_schedule WHERE id=%s", (run["schedule_id"],)).fetchone()
    try:
        if not s:
            raise LookupError("The schedule was deleted.")
        tenant = next((t for t in tenancy.all_tenants() if t.tenant_id == s["tenant_id"]), None)
        if not tenant or tenant.dashboard_kind != "pack":
            raise LookupError("The organisation has no dashboard pack any more.")
        _store(tenant, s["owner_id"], s["title"], list(s["dashboards"]), s["period"], s.get("filters") or s["division"], "schedule",
               s["id"], s.get("style"), run_id=run["id"], engine=s.get("engine") or "opus", slides=s.get("slides") or 10)
        return "done"
    except Exception as exc:  # noqa: BLE001 — kept on the run, shown under Reports, tried again
        logger.exception("Weekly report run %s (schedule %s) failed", run["id"], run["schedule_id"])
        msg = str(exc.detail if isinstance(exc, HTTPException) else exc) or type(exc).__name__
        final = isinstance(exc, LookupError) or run["attempts"] >= MAX_ATTEMPTS
        with _conn() as c:
            c.execute("""UPDATE pack_report_run SET status=%s, error=%s, lease_until=NULL,
                             next_attempt_at=now() + make_interval(secs => %s), finished_at=CASE WHEN %s THEN now() END
                         WHERE id=%s""",
                      ("failed" if final else "queued", msg[:500], backoff_seconds(run["attempts"]), final, run["id"]))
        return "failed" if final else "retry"


def tick() -> int:
    """One scheduler pass: due schedules get their week's run and move on; queued runs (new or to retry) are made."""
    _ensure()
    made = 0
    with _conn() as c:
        if not c.execute("SELECT pg_try_advisory_lock(%s) AS ok", (LOCK_KEY,)).fetchone()["ok"]:
            return 0
        try:
            queue_due()
            while not _stop.is_set():
                run = _claim(c)
                if not run:
                    break
                made += int(make_run(run) == "done")
        finally:
            c.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))
    return made


def _loop() -> None:
    while not _stop.is_set():
        try:
            tick()
        except Exception:  # noqa: BLE001 — the loop outlives a bad pass
            logger.exception("Report scheduler pass failed")
        _stop.wait(TICK)


_started = False


def start_scheduler() -> None:
    """Start the scheduler (from the app's lifespan only)."""
    global _started, _thread
    if _started or os.environ.get("PACK_REPORT_SCHEDULER", "1") == "0":
        return
    _started = True
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="pack-reports", daemon=True)
    _thread.start()


def stop_scheduler(timeout: float = 2.0) -> None:
    global _started, _thread
    _stop.set()
    if _thread is not None:
        _thread.join(timeout)
    _thread = None
    _started = False


# ----------------------------------------------------------------------------------------------- API


def _who(request: Request) -> tuple[tenancy.Tenant, str]:
    tenant = tenancy.require_kind(request, "pack") if hasattr(tenancy, "require_kind") else tenancy.require(request)
    if tenant.dashboard_kind != "pack":
        raise HTTPException(404, "Dashboard reports are part of dashboard packs.")
    return tenant, request.headers.get(tenancy.USER_HEADER) or ""


Period = str  # one of the pack's periods; build_deck falls back to the pack's default


def _export_params(ids: list[str], period: str | None, pack: dict[str, Any], query: Any) -> dict[str, Any]:
    """What a dashboard export was made from, kept with the file so Exports can make it again as PDF or Excel."""
    return {"dashboards": ids, "period": period,
            "filters": {k: v for k, v in D.filters_from(pack, query).items() if v and v != "all"}}


@router.get("/packs/export/pptx")
async def export_pptx(request: Request, dashboards: str = "", period: str | None = None, title: str | None = None,
                      style: str | None = None) -> Response:
    """Download dashboards as a PowerPoint deck (comma-separated dashboard ids; none = all)."""
    tenant, uid = await run_in_threadpool(_who, request)
    from . import library  # noqa: PLC0415

    await run_in_threadpool(library.require_tool, tenant.tenant_id, "powerpoint")
    ids = [i for i in dashboards.split(",") if i]
    instruction = await run_in_threadpool(instruction_for, tenant.tenant_id, uid, style) if style else None
    pack = await run_in_threadpool(D.pack_for, tenant)
    body, n = await run_in_threadpool(build_deck, tenant, ids, period, D.filters_from(pack, request.query_params), title, uid,
                                      instruction)
    name = _filename(title or (ids[0] if len(ids) == 1 else "dashboards"))
    # kept with a task for the person, and on Spaces → Exports (owner, 19 Nov 2026)
    from auto_ontology.server import exports  # noqa: PLC0415

    def _as_of() -> str | None:
        try:
            p = period if period in {x["value"] for x in D.pack_periods(pack)} else D.default_period(pack)
            return str(D.period_values(tenant, pack, p)["cur_end"])[:10]
        except Exception:  # noqa: BLE001 — the as-of date is shown when known, never guessed
            return None

    as_of = await run_in_threadpool(_as_of)
    kept = await run_in_threadpool(exports.record, tenant.tenant_id, uid, title=name.rsplit(".", 1)[0], fmt="pptx",
                                   source="dashboard", body=body, as_of=as_of,
                                   params=_export_params(ids, period, pack, request.query_params))
    return Response(body, media_type=PPTX, headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Slides": str(n),
                                                    **exports.recorded_headers(kept)})


@router.get("/packs/export/{fmt}")
async def export_rows(fmt: Literal["pdf", "xlsx"], request: Request, dashboards: str = "", period: str | None = None,
                      title: str | None = None) -> Response:
    """Download the rows behind dashboards as a PDF or an Excel workbook (comma-separated dashboard ids; none = all),
    with the data as-of date and the scope on every page or sheet. Kept on Canvas → Exports with a task."""
    tenant, uid = await run_in_threadpool(_who, request)
    ids = [i for i in dashboards.split(",") if i]
    pack = await run_in_threadpool(D.pack_for, tenant)
    doc = await run_in_threadpool(dashboard_tables, tenant, ids, period, D.filters_from(pack, request.query_params), uid)
    body = await run_in_threadpool(to_pdf if fmt == "pdf" else to_xlsx, doc)
    name = _filename(title or (ids[0] if len(ids) == 1 else "dashboards")).rsplit(".", 1)[0] + f".{fmt}"
    from auto_ontology.server import exports  # noqa: PLC0415

    kept = await run_in_threadpool(exports.record, tenant.tenant_id, uid, title=name.rsplit(".", 1)[0], fmt=fmt,
                                   source="dashboard", body=body, as_of=doc["as_of"],
                                   params=_export_params(ids, period, pack, request.query_params))
    return Response(body, media_type=exports.MEDIA[fmt],
                    headers={"Content-Disposition": f'attachment; filename="{name}"', **exports.recorded_headers(kept)})


class ScheduleIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    dashboards: list[str] = Field(min_length=1, max_length=12)
    period: str = "quarter"
    division: str = "all"
    # every filter of the pack by id (division above is kept for older callers)
    filters: dict[str, str] = {}
    weekday: int = Field(ge=0, le=6)
    hour: int = Field(ge=0, le=23)
    tz: str = "UTC"
    style: str | None = Field(None, max_length=40, description="A skill key or prompt:<id>")
    engine: Literal["opus", "slidepoise"] = "opus"
    slides: int = Field(10, ge=3, le=15)


@router.get("/packs/reports")
async def reports(request: Request) -> dict[str, Any]:
    """Your weekly report schedules (each with its last run: done, waiting to be tried again or failed, and why),
    the decks made for you (newest first) and the recent scheduled runs."""
    tenant, uid = await run_in_threadpool(_who, request)

    def q() -> dict[str, Any]:
        _ensure()
        with _conn() as c:
            sch = c.execute("""SELECT s.id, s.title, s.dashboards, s.period, s.division, s.filters, s.weekday, s.hour, s.tz, s.enabled,
                                      s.next_run_at, s.last_run_at, s.created_at, s.style,
                                      r.status AS last_status, r.error AS last_error, r.attempts AS last_attempts,
                                      r.next_attempt_at AS last_next_attempt_at, r.due_at AS last_due_at
                               FROM pack_report_schedule s
                               LEFT JOIN LATERAL (SELECT * FROM pack_report_run x WHERE x.schedule_id = s.id
                                                  ORDER BY x.due_at DESC LIMIT 1) r ON true
                               WHERE s.tenant_id=%s AND s.owner_id=%s ORDER BY s.id""", (tenant.tenant_id, uid)).fetchall()
            runs = c.execute("SELECT id, schedule_id, due_at, status, attempts, next_attempt_at, error, file_id, started_at, finished_at "
                             "FROM pack_report_run WHERE tenant_id=%s AND owner_id=%s ORDER BY due_at DESC LIMIT 30",
                             (tenant.tenant_id, uid)).fetchall()
            files = c.execute("SELECT id, title, dashboards, period, slides, size, ms, trigger, created_at, schedule_id FROM pack_report_file "
                              "WHERE tenant_id=%s AND owner_id=%s ORDER BY created_at DESC LIMIT 60", (tenant.tenant_id, uid)).fetchall()
        dash = {d["id"]: d["title"] for d in D.pack_for(tenant)["dashboards"]}
        try:
            from . import custom

            for m in custom.list_mine(tenant, uid).get("dashboards", []):
                dash[f"mine:{m['id']}"] = m["title"]
        except Exception:  # noqa: BLE001
            pass
        return {"schedules": sch, "files": files, "dashboards": dash, "runs": runs}

    return await run_in_threadpool(q)


@router.post("/packs/reports/schedules")
async def create_schedule(body: ScheduleIn, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)

    def do() -> dict[str, Any]:
        _ensure()
        known = {d["id"] for d in D.pack_for(tenant)["dashboards"]}
        ids = [i for i in body.dashboards if i in known or (i.startswith("mine:") and i[5:].isdigit())]
        if not ids:
            raise HTTPException(422, "Choose at least one dashboard of your organisation.")
        nxt = next_run(body.weekday, body.hour, body.tz, datetime.now(timezone.utc))
        with _conn() as c:
            pack = D.pack_for(tenant)
            ids_ok = {f["id"] for f in pack.get("filters", [])}
            chosen = {k: v for k, v in {**({"division": body.division} if body.division != "all" else {}), **body.filters}.items()
                      if k in ids_ok and v and v != "all"}
            period = body.period if body.period in {p["value"] for p in D.pack_periods(pack)} else D.default_period(pack)
            return c.execute("""INSERT INTO pack_report_schedule (tenant_id, owner_id, title, dashboards, period, division, filters, weekday, hour, tz, next_run_at, style, engine, slides)
                                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                             (tenant.tenant_id, uid, body.title.strip(), psycopg.types.json.Jsonb(ids), period, chosen.get("division", "all"),
                              psycopg.types.json.Jsonb(chosen), body.weekday, body.hour, body.tz, nxt, body.style, body.engine, body.slides)).fetchone()

    return await run_in_threadpool(do)


class ScheduleChange(BaseModel):
    enabled: bool | None = None


@router.patch("/packs/reports/schedules/{sid}")
async def change_schedule(sid: int, body: ScheduleChange, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)

    def do() -> dict[str, Any]:
        _ensure()
        with _conn() as c:
            r = c.execute("UPDATE pack_report_schedule SET enabled=COALESCE(%s, enabled) WHERE id=%s AND tenant_id=%s AND owner_id=%s RETURNING *",
                          (body.enabled, sid, tenant.tenant_id, uid)).fetchone()
        if not r:
            raise HTTPException(404, "No such schedule.")
        return r

    return await run_in_threadpool(do)


@router.delete("/packs/reports/schedules/{sid}")
async def delete_schedule(sid: int, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)

    def do() -> dict[str, Any]:
        _ensure()
        with _conn() as c:
            r = c.execute("DELETE FROM pack_report_schedule WHERE id=%s AND tenant_id=%s AND owner_id=%s RETURNING id",
                          (sid, tenant.tenant_id, uid)).fetchone()
        if not r:
            raise HTTPException(404, "No such schedule.")
        return {"deleted": sid}

    return await run_in_threadpool(do)


@router.post("/packs/reports/schedules/{sid}/run")
async def run_schedule(sid: int, request: Request) -> dict[str, Any]:
    """Make this week's deck now (it is stored with the schedule's other decks)."""
    tenant, uid = await run_in_threadpool(_who, request)

    def do() -> dict[str, Any]:
        _ensure()
        with _conn() as c:
            s = c.execute("SELECT * FROM pack_report_schedule WHERE id=%s AND tenant_id=%s AND owner_id=%s", (sid, tenant.tenant_id, uid)).fetchone()
        if not s:
            raise HTTPException(404, "No such schedule.")
        return _store(tenant, uid, s["title"], list(s["dashboards"]), s["period"], s.get("filters") or s["division"], "manual", sid,
                      s.get("style"), engine=s.get("engine") or "opus", slides=s.get("slides") or 10)

    return await run_in_threadpool(do)


@router.get("/packs/reports/files/{fid}")
async def download_file(fid: int, request: Request) -> Response:
    tenant, uid = await run_in_threadpool(_who, request)

    def q() -> dict[str, Any] | None:
        _ensure()
        with _conn() as c:
            return c.execute("SELECT title, body, created_at FROM pack_report_file WHERE id=%s AND tenant_id=%s AND owner_id=%s",
                             (fid, tenant.tenant_id, uid)).fetchone()

    r = await run_in_threadpool(q)
    if not r:
        raise HTTPException(404, "No such report.")
    return Response(bytes(r["body"]), media_type=PPTX,
                    headers={"Content-Disposition": f'attachment; filename="{_filename(r["title"])}"'})


@router.delete("/packs/reports/files/{fid}")
async def delete_file(fid: int, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)

    def do() -> dict[str, Any]:
        _ensure()
        with _conn() as c:
            r = c.execute("DELETE FROM pack_report_file WHERE id=%s AND tenant_id=%s AND owner_id=%s RETURNING id", (fid, tenant.tenant_id, uid)).fetchone()
        if not r:
            raise HTTPException(404, "No such report.")
        return {"deleted": fid}

    return await run_in_threadpool(do)


class PromptIn(BaseModel):
    name: str = Field(min_length=3, max_length=80)
    text: str = Field(min_length=10, max_length=2000)
    shared: bool = False


@router.get("/packs/reports/prompts")
async def prompts(request: Request) -> dict[str, Any]:
    """The built-in report skills and the prompts of your organisation you may use (yours and shared ones)."""
    tenant, uid = await run_in_threadpool(_who, request)

    def q() -> dict[str, Any]:
        _ensure()
        with _conn() as c:
            rows = c.execute("SELECT id, name, text, shared, owner_id = %s AS mine, created_at FROM pack_report_prompt "
                             "WHERE tenant_id=%s AND (owner_id=%s OR shared) ORDER BY name", (uid, tenant.tenant_id, uid)).fetchall()
        return {"skills": [{"key": k, **v} for k, v in SKILLS.items()], "prompts": rows}

    return await run_in_threadpool(q)


@router.post("/packs/reports/prompts")
async def add_prompt(body: PromptIn, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)

    def do() -> dict[str, Any]:
        _ensure()
        with _conn() as c:
            return c.execute("INSERT INTO pack_report_prompt (tenant_id, owner_id, name, text, shared) VALUES (%s,%s,%s,%s,%s) "
                             "RETURNING id, name, text, shared, true AS mine, created_at",
                             (tenant.tenant_id, uid, body.name.strip(), body.text.strip(), body.shared)).fetchone()

    return await run_in_threadpool(do)


@router.delete("/packs/reports/prompts/{pid}")
async def delete_prompt(pid: int, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)

    def do() -> dict[str, Any]:
        _ensure()
        with _conn() as c:
            r = c.execute("DELETE FROM pack_report_prompt WHERE id=%s AND tenant_id=%s AND owner_id=%s RETURNING id", (pid, tenant.tenant_id, uid)).fetchone()
        if not r:
            raise HTTPException(404, "No such prompt.")
        return {"deleted": pid}

    return await run_in_threadpool(do)
