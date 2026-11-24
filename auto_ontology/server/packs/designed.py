"""Designed decks: a dashboard report designed slide by slide by an AI agent with SlidePoise, in the background.

A person asks for one from Export. The backend first builds the instant deck (packs/reports.py: the storyline computed
from the rows, every figure with its source) and reads from it, slide by slide, every text, table and chart series:
that is the brief and the data the agent may use, and nothing else. The deck runner on the host (the Claude CLI proxy,
deck_runner.py: Codex or Claude Code with the SlidePoise skill and an image tool) designs every slide, rebuilds it as
editable PowerPoint and returns it; it makes one deck at a time, so jobs wait in a queue here. The returned deck is
checked: every number on a slide and every chart value must be in the brief or the data. A deck that passes lands under
Reports; one with a number the data does not have is kept as "needs review", with those numbers listed, never silently.

Several replicas, restarts at any time: one process follows the queue (an advisory lock). A deck is marked 'starting'
with a run id of our own (client_run_id) before it is posted, so a process that stops between the post and recording
the runner's id leaves a row the next pass re-attaches to the run already made instead of posting the deck twice. A
running deck has a deadline (DESIGNED_DECK_DEADLINE_S from its start): past it the deck is failed and the queue moves
on. The next deck is taken from the organisation that waited longest since its last deck (fairness between
organisations), oldest first within it.
"""

from __future__ import annotations

import io
import json
import logging
import os
import re
import threading
import uuid
import zipfile
from datetime import datetime
from typing import Any, Literal

import httpx
import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from auto_ontology.server import advisory_locks, tenancy

from . import dashboards as D

logger = logging.getLogger(__name__)
router = APIRouter()

RUNNER = os.environ.get("DECK_RUNNER_URL", "http://host.docker.internal:8787")
# The deck runner on the host refuses callers without its shared secret (PROXY_TOKEN there, LLM_PROXY_TOKEN here).
_RUNNER_AUTH = {"Authorization": f"Bearer {os.environ['LLM_PROXY_TOKEN']}"} if os.environ.get("LLM_PROXY_TOKEN") else {}
# the SlidePoise agent: claude (Opus 5.5 plans, builds and reviews; Codex draws the slide images; owner, 18 Nov 2026) or codex
AGENT = os.environ.get("DESIGNED_DECK_AGENT", "claude")
POLL_S = 15
LOCK_KEY = advisory_locks.DESIGNED_DECKS
# A deck still running this long after it started is failed (the runner stops its own runs after DECK_RUN_TIMEOUT_S,
# 2400 s by default; the margin covers fetching and checking the deck).
DEADLINE_S = int(os.environ.get("DESIGNED_DECK_DEADLINE_S", "3600"))

DDL = """
CREATE TABLE IF NOT EXISTS pack_designed_deck (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, owner_id text NOT NULL, title text NOT NULL,
    dashboards jsonb NOT NULL, period text NOT NULL, filters jsonb NOT NULL DEFAULT '{}', style text,
    status text NOT NULL DEFAULT 'queued', source bytea NOT NULL, source_slides int NOT NULL,
    brief text NOT NULL DEFAULT '', data jsonb NOT NULL DEFAULT '{}', run_id text, agent text,
    report_file_id bigint, checks jsonb NOT NULL DEFAULT '{}', progress text, error text, seconds int,
    created_at timestamptz NOT NULL DEFAULT now(), started_at timestamptz, finished_at timestamptz);
CREATE INDEX IF NOT EXISTS pack_designed_deck_owner ON pack_designed_deck (tenant_id, owner_id, created_at DESC);
CREATE INDEX IF NOT EXISTS pack_designed_deck_queue ON pack_designed_deck (status, created_at);
-- our own id of the runner's run, set before the post (a retry after a crash re-attaches instead of posting twice)
ALTER TABLE pack_designed_deck ADD COLUMN IF NOT EXISTS client_run_id text;
-- who makes the deck: 'slidepoise' (designed slide by slide, ~20 min) or 'opus' (Opus 5.5 writes it directly, minutes)
ALTER TABLE pack_designed_deck ADD COLUMN IF NOT EXISTS engine text NOT NULL DEFAULT 'slidepoise';
-- how many slides the reader asked for (the agent's deck, not the source deck's tile count)
ALTER TABLE pack_designed_deck ADD COLUMN IF NOT EXISTS slides int;
"""
_ready = False
_started = False
_stop = threading.Event()
_thread: threading.Thread | None = None


def _conn() -> psycopg.Connection:
    return psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True, row_factory=dict_row)


def _ensure() -> None:
    global _ready
    if not _ready:
        tenancy.ensure()
        from . import reports  # noqa: PLC0415 — pack_report_file, where finished decks are kept

        reports._ensure()  # noqa: SLF001
        with _conn() as c:
            c.execute(DDL)
        _ready = True


# ----------------------------------------------------------------------------------------------- what the agent gets


def slides_of(body: bytes) -> list[dict[str, Any]]:
    """Per slide of a deck: its texts, its tables (rows of cells) and its charts (type, categories, series)."""
    from pptx import Presentation  # noqa: PLC0415

    out = []
    for slide in Presentation(io.BytesIO(body)).slides:
        s: dict[str, Any] = {"texts": [], "tables": [], "charts": []}

        def walk(shapes: Any, s: dict[str, Any] = s) -> None:
            for sh in shapes:
                if hasattr(sh, "shapes"):
                    walk(sh.shapes)
                if getattr(sh, "has_text_frame", False) and sh.has_text_frame and sh.text_frame.text.strip():
                    s["texts"].append(sh.text_frame.text.strip())
                if getattr(sh, "has_table", False) and sh.has_table:
                    s["tables"].append([[c.text for c in r.cells] for r in sh.table.rows])
                if getattr(sh, "has_chart", False) and sh.has_chart:
                    ch = sh.chart
                    try:
                        cats = [str(c) for c in ch.plots[0].categories]
                    except Exception:  # noqa: BLE001
                        cats = []
                    s["charts"].append({"type": str(ch.chart_type).split(" ")[0], "categories": cats,
                                        "series": [{"name": se.name, "values": [v for v in se.values]}
                                                   for p in ch.plots for se in p.series]})

        walk(slide.shapes)
        out.append(s)
    return out


def brief_for(title: str, organisation: str, scope: str, slides: list[dict[str, Any]], synthetic: bool,
              target: int | None = None) -> str:
    if target and target != len(slides):
        how = (f"The deck has {target} slides. The source slides below are its material: split, combine or add slides "
               "(an opening summary, a closing slide of decisions) to reach that number, keeping each source slide's "
               "message and every figure exactly as written; a slide the data cannot fill says so as a labelled gap. ")
    else:
        how = "Design one slide for each slide below, in this order, keeping each slide's message (its action title and takeaway) and every figure exactly as written. "
    lines = [f"A report of {organisation}'s dashboards: {scope}.", how + "The source line belongs on every content slide."]
    if synthetic:
        lines.append("The data is synthetic demo data: keep the note 'synthetic demo data' in the footer.")
    for i, s in enumerate(slides, 1):
        lines += ["", f"## Slide {i}", *[f"- {t}" for t in s["texts"]]]
        for tb in s["tables"]:
            lines.append("Table: " + json.dumps(tb, ensure_ascii=False))
        for ch in s["charts"]:
            lines.append("Chart: " + json.dumps(ch, ensure_ascii=False))
    return "\n".join(lines)


# ----------------------------------------------------------------------------------------------- the check

_A_T = re.compile(r"<a:t>([^<]*)</a:t>")
_C_V = re.compile(r"<c:v>([^<]*)</c:v>")
_NUM = re.compile(r"(?<![A-Za-z0-9])[-+−]?\d[\d,]*(?:\.\d+)?")


def _norm(n: str) -> str:
    return n.replace(",", "").replace("−", "-").lstrip("+-")


def check(pptx: bytes, brief: str, data: dict[str, Any]) -> dict[str, Any]:
    """Every number written on the slides must be in the brief or the data (page numbers, small counts and years
    excepted); every chart value must be one of the data's chart values or a number the brief writes."""
    texts, values = [], []
    with zipfile.ZipFile(io.BytesIO(pptx)) as z:
        for name in z.namelist():
            if re.match(r"ppt/slides/slide\d+\.xml$", name):
                texts += _NUM.findall(" ".join(_A_T.findall(z.read(name).decode("utf8", "ignore"))))
            elif re.match(r"ppt/charts/chart\d+\.xml$", name):
                for v in _C_V.findall(z.read(name).decode("utf8", "ignore")):
                    try:
                        values.append(float(v))
                    except ValueError:
                        pass
    source = brief + json.dumps(data, ensure_ascii=False)
    allowed = {_norm(n) for n in _NUM.findall(source)}
    misses = sorted({n for n in (_norm(x) for x in texts)
                     if n not in allowed and not (n.isdigit() and int(n) <= 40) and not re.fullmatch(r"20\d\d", n)})
    known = [float(v) for s in data.get("slides", []) for ch in s["charts"] for se in ch["series"] for v in se["values"]
             if isinstance(v, (int, float))]
    for n in allowed:
        try:
            known.append(float(n))
        except ValueError:
            pass
    bad = sorted({v for v in values if not any(abs(v - x) <= max(1e-6, abs(x) * 1e-3) for x in known)})
    return {"ok": not misses and not bad, "numbers_checked": len(texts), "chart_values_checked": len(values),
            "not_in_data": misses[:40], "chart_values_not_in_data": bad[:40]}


# ----------------------------------------------------------------------------------------------- people


class DesignRequest(BaseModel):
    dashboards: list[str] = Field(min_length=1, max_length=12)
    period: str | None = None
    title: str | None = Field(None, max_length=120)
    style: str | None = Field(None, max_length=40, description="A report skill key or prompt:<id> for the words")
    filters: dict[str, str] = {}
    engine: Literal["slidepoise", "opus"] = "opus"  # Opus 5.5 writes the deck directly by default (owner, 19 Nov 2026)
    slides: int = Field(10, ge=3, le=15, description="Slides in the agent's deck; not tied to the number of tiles")


def request_deck(tenant: tenancy.Tenant, uid: str, body: DesignRequest) -> dict[str, Any]:
    from . import library, reports  # noqa: PLC0415

    library.require_tool(tenant.tenant_id, "designed_deck")
    _ensure()
    pack = D.pack_for(tenant)
    period = body.period if body.period in {p["value"] for p in D.pack_periods(pack)} else D.default_period(pack)
    filters = {k: v for k, v in body.filters.items() if v and v != "all"}
    names = {d["id"]: d["title"] for d in pack.get("dashboards", [])}
    title = (body.title or "").strip() or (names.get(body.dashboards[0], "Dashboard report") if len(body.dashboards) == 1 else "Dashboard report")
    with _conn() as c:
        busy = c.execute("SELECT count(*) AS n FROM pack_designed_deck WHERE tenant_id=%s AND owner_id=%s AND status IN ('queued','starting','running')",
                         (tenant.tenant_id, uid)).fetchone()["n"]
    if busy >= 2:
        raise HTTPException(429, "You have two designed decks in the making; wait until one is ready.")
    source, n = reports.build_deck(tenant, body.dashboards, period, filters, title, uid,
                                   reports.instruction_for(tenant.tenant_id, uid, body.style))
    slides = slides_of(source)
    scope = f"{D.period_label(pack, period)}" + (f", {', '.join(filters.values())}" if filters else "")
    data = {"organisation": tenant.display_name, "title": title, "period": period, "slides": slides}
    brief = brief_for(title, tenant.display_name, scope, slides, tenant.synthetic, body.slides)
    instruction = reports.instruction_for(tenant.tenant_id, uid, body.style) if body.style else None
    if instruction:
        # the writing style or prompt the reader chose shapes the agent's deck too, not only the source deck's words
        brief += f"\n\n## The organisation's instruction for this deck\n\n{instruction}\n"
    with _conn() as c:
        row = c.execute("""INSERT INTO pack_designed_deck (tenant_id, owner_id, title, dashboards, period, filters, style, source,
                                                          source_slides, brief, data, engine, slides)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id, title, status, created_at""",
                        (tenant.tenant_id, uid, title, json.dumps(body.dashboards), period, json.dumps(filters), body.style,
                         source, n, brief, json.dumps(data, default=str), body.engine, body.slides)).fetchone()
    return {**row, "source_slides": n}


def mine(tenant: tenancy.Tenant, uid: str) -> list[dict[str, Any]]:
    _ensure()
    with _conn() as c:
        return c.execute("""SELECT id, title, engine, dashboards, period, status, source_slides, report_file_id, checks, progress, error,
                                   seconds, created_at, started_at, finished_at FROM pack_designed_deck
                            WHERE tenant_id=%s AND owner_id=%s ORDER BY created_at DESC LIMIT 20""", (tenant.tenant_id, uid)).fetchall()


def runner_status() -> dict[str, Any]:
    """Whether the deck runner on the host is reachable, and which agents it can use."""
    try:
        with httpx.Client(base_url=RUNNER, headers=_RUNNER_AUTH, timeout=5) as http:
            a = http.get("/slidepoise/agents").json()
        engines = {"slidepoise": bool(a.get(AGENT) and a.get("slidepoise") and a.get("codex")), "opus": bool(a.get("claude"))}
        return {"reachable": True, "agent": AGENT, "ready": any(engines.values()), "engines": engines}
    except Exception:  # noqa: BLE001
        return {"reachable": False, "agent": AGENT, "ready": False, "engines": {"slidepoise": False, "opus": False}}


def _who(request: Request) -> tuple[tenancy.Tenant, str]:
    tenant = tenancy.require(request)
    if tenant.dashboard_kind != "pack":
        raise HTTPException(404, "Designed decks are part of dashboard packs.")
    return tenant, request.headers.get(tenancy.USER_HEADER) or ""


@router.post("/packs/designed-decks", status_code=202)
async def post_designed(body: DesignRequest, request: Request) -> dict[str, Any]:
    """Ask for a deck designed slide by slide (SlidePoise); it is made in the background and appears under Reports."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(request_deck, tenant, uid, body)


@router.get("/packs/designed-decks")
async def get_designed(request: Request) -> dict[str, Any]:
    """Your designed decks and where each one is, and whether the deck runner can make them now."""
    tenant, uid = await run_in_threadpool(_who, request)
    return {"decks": await run_in_threadpool(mine, tenant, uid), "runner": await run_in_threadpool(runner_status)}


@router.delete("/packs/designed-decks/{did}")
async def cancel_designed(did: int, request: Request) -> dict[str, Any]:
    """Cancel a deck that has not started yet."""
    tenant, uid = await run_in_threadpool(_who, request)
    _ensure()
    with _conn() as c:
        r = c.execute("UPDATE pack_designed_deck SET status='cancelled', finished_at=now() WHERE id=%s AND tenant_id=%s AND owner_id=%s "
                      "AND status='queued' RETURNING id", (did, tenant.tenant_id, uid)).fetchone()
    if not r:
        raise HTTPException(409, "Only a deck that has not started can be cancelled.")
    return {"cancelled": did}


# ----------------------------------------------------------------------------------------------- the worker


def _palette(tenant_id: str) -> tuple[str, str]:
    """The organisation's accent and highlight (Admin → Brand), for the agent's colours."""
    try:
        from . import brand  # noqa: PLC0415

        t = next(x for x in tenancy.all_tenants() if x.tenant_id == tenant_id)
        b = getattr(t, "brand", None) or {}
        tokens = b.get("tokens") or brand.PALETTES.get(b.get("palette") or "linear", {}).get("tokens") or {}
        acc, hi = tokens.get("accent", "#5A00DB"), tokens.get("lime", "#B6F23A")
        ok = re.compile(r"^#[0-9A-Fa-f]{6}$")
        return (acc if ok.match(acc) else "#5A00DB"), (hi if ok.match(hi) else "#B6F23A")
    except Exception:  # noqa: BLE001
        return "#5A00DB", "#B6F23A"


def _finish(job: dict[str, Any], http: httpx.Client) -> None:
    pptx = http.get(f"/slidepoise/runs/{job['run_id']}/deck", timeout=120).content
    result = check(pptx, job["brief"], job["data"])
    from pptx import Presentation  # noqa: PLC0415

    slides = len(Presentation(io.BytesIO(pptx)).slides)
    status = "done" if result["ok"] else "needs_review"
    # the report file and the deck's new state in one transaction: a stop in between cannot leave a second file
    with psycopg.connect(tenancy._dsn(tenancy.DB), row_factory=dict_row) as c:  # noqa: SLF001
        if not c.execute("SELECT 1 FROM pack_designed_deck WHERE id=%s AND status='running' FOR UPDATE", (job["id"],)).fetchone():
            return  # finished already (or failed past its deadline)
        fid = c.execute("""INSERT INTO pack_report_file (tenant_id, owner_id, title, dashboards, period, slides, size, ms, trigger, body)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                        (job["tenant_id"], job["owner_id"], f"{job['title']} · designed", json.dumps(job["dashboards"]), job["period"],
                         slides, len(pptx), int((job.get("seconds") or 0) * 1000), "designed" if result["ok"] else "designed-review",
                         pptx)).fetchone()["id"]
        c.execute("UPDATE pack_designed_deck SET status=%s, report_file_id=%s, checks=%s, finished_at=now(), progress=NULL WHERE id=%s",
                  (status, fid, json.dumps(result), job["id"]))
    # the finished deck is kept with a task for its owner, and on Spaces → Exports (owner, 19 Nov 2026)
    from auto_ontology.server import exports  # noqa: PLC0415

    exports.record(job["tenant_id"], job["owner_id"], title=f"{job['title']} · designed", fmt="pptx", source="designed_deck",
                   body=pptx)


def expire(c: psycopg.Connection) -> int:
    """Fail every deck that is still running past its deadline, so the queue is not blocked by a run nobody follows."""
    rows = c.execute(f"""UPDATE pack_designed_deck SET status='failed', finished_at=now(), progress=NULL,
                             error='No result from the deck runner within {DEADLINE_S // 60} minutes; ask for the deck again.'
                         WHERE status IN ('running', 'starting')
                           AND coalesce(started_at, created_at) < now() - interval '{DEADLINE_S} seconds'
                         RETURNING id""").fetchall()
    return len(rows)


def next_queued(c: psycopg.Connection) -> dict[str, Any] | None:
    """The next deck: of the organisation whose last deck started longest ago (never first), its oldest one."""
    return c.execute("""SELECT q.* FROM pack_designed_deck q
                        LEFT JOIN (SELECT tenant_id, max(started_at) AS last FROM pack_designed_deck
                                   WHERE started_at IS NOT NULL GROUP BY tenant_id) l ON l.tenant_id = q.tenant_id
                        WHERE q.status='queued'
                        ORDER BY l.last NULLS FIRST, q.created_at LIMIT 1""").fetchone()


def _busy_run_id(r: httpx.Response) -> str | None:
    """The run id in the runner's 409 ("A deck is being made already (<id>)")."""
    try:
        m = re.search(r"\(([A-Za-z0-9]+)\)", str(r.json().get("detail") or ""))
    except Exception:  # noqa: BLE001
        return None
    return m.group(1) if m else None


def _payload(job: dict[str, Any]) -> dict[str, Any]:
    acc, hi = _palette(job["tenant_id"])
    org = job["data"].get("organisation") or job["tenant_id"]
    opus = job.get("engine") == "opus"
    return {"agent": "claude" if opus else AGENT, "mode": "direct" if opus else "slidepoise", "title": f"{job['title']} · {org}", "brief": job["brief"], "data": job["data"],
            "slides": max(3, min(15, job.get("slides") or job["source_slides"])), "organisation": org,
            "audience": f"{org}'s management team", "accent": acc, "highlight": hi,
            # our own id of the run: a runner that knows it answers a repeated post with the run it made already
            "client_run_id": job["client_run_id"]}


def _reattach(job: dict[str, Any], http: httpx.Client, r: httpx.Response) -> str | None:
    """After a stop between our post and recording its answer: the runner's run that is ours, or None. A runner that
    echoes client_run_id is matched on it; the current runner (one run at a time, no id of ours) is matched on the
    busy run's title and on it having started after we marked the deck as starting."""
    if r.status_code < 400:
        body = r.json()
        if body.get("client_run_id") == job["client_run_id"] or body.get("existing"):
            return body.get("id")
        return None
    rid = _busy_run_id(r) if r.status_code == 409 else None
    if not rid:
        return None
    try:
        s = http.get(f"/slidepoise/runs/{rid}").json()
    except Exception:  # noqa: BLE001
        return None
    if s.get("client_run_id"):
        return rid if s["client_run_id"] == job["client_run_id"] else None
    began = job.get("started_at")
    after = isinstance(began, datetime) and float(s.get("started_at") or 0) >= began.timestamp() - 5
    return rid if s.get("title") == _payload(job)["title"] and after else None


def _start(c: psycopg.Connection, job: dict[str, Any], http: httpx.Client) -> None:
    """Post one deck to the runner: marked 'starting' with our run id first, then the post, then the runner's id. A
    deck found 'starting' (the process stopped in between) is re-attached to its run, or posted again only when the
    runner has no run of it."""
    if job["status"] == "queued":
        job = c.execute("""UPDATE pack_designed_deck SET status='starting', client_run_id=coalesce(client_run_id, %s),
                               started_at=now(), progress='Sending the deck to the runner'
                           WHERE id=%s AND status='queued' RETURNING *""", (uuid.uuid4().hex, job["id"])).fetchone()
        if not job:
            return
        retry = False
    else:
        retry = True
    r = http.post("/slidepoise/runs", json=_payload(job), headers={"Idempotency-Key": job["client_run_id"]})
    run_id = None
    if retry:
        run_id = _reattach(job, http, r)
        if run_id is None and r.status_code < 400:
            run_id = r.json()["id"]  # the runner had no run of ours: this post is the deck's run
    elif r.status_code < 400:
        run_id = r.json()["id"]
    if run_id is None:
        if r.status_code == 409:
            # the runner is making another deck: wait in the queue (keeping our run id and the place)
            c.execute("UPDATE pack_designed_deck SET status='queued', started_at=NULL, "
                      "progress='Waiting: the deck runner is making another deck' WHERE id=%s", (job["id"],))
            return
        c.execute("UPDATE pack_designed_deck SET status='queued', started_at=NULL WHERE id=%s", (job["id"],))
        r.raise_for_status()
        return
    c.execute("UPDATE pack_designed_deck SET status='running', run_id=%s, agent=%s, progress='Planning the deck' "
              "WHERE id=%s", (run_id, AGENT, job["id"]))


def tick() -> None:
    """Fail decks past their deadline, follow the running deck, re-attach a deck left starting; when the runner is
    free, start the next one in the queue."""
    _ensure()
    with _conn() as c:
        if not c.execute("SELECT pg_try_advisory_lock(%s) AS ok", (LOCK_KEY,)).fetchone()["ok"]:
            return
        try:
            expire(c)
            with httpx.Client(base_url=RUNNER, headers=_RUNNER_AUTH, timeout=30) as http:
                for job in c.execute("SELECT * FROM pack_designed_deck WHERE status='running' AND run_id IS NOT NULL").fetchall():
                    try:
                        s = http.get(f"/slidepoise/runs/{job['run_id']}").json()
                    except Exception as exc:  # noqa: BLE001 — the runner is away; try again later
                        c.execute("UPDATE pack_designed_deck SET progress=%s WHERE id=%s", (f"Waiting for the deck runner: {exc}"[:200], job["id"]))
                        continue
                    if s.get("detail") == "No such run":
                        c.execute("UPDATE pack_designed_deck SET status='failed', error='The deck runner lost this run', finished_at=now() WHERE id=%s",
                                  (job["id"],))
                        continue
                    c.execute("UPDATE pack_designed_deck SET progress=%s, seconds=%s WHERE id=%s",
                              ((s.get("said") or "Designing")[:220], s.get("seconds"), job["id"]))
                    if s.get("status") == "done":
                        try:
                            _finish({**job, "seconds": s.get("seconds")}, http)
                        except Exception as exc:  # noqa: BLE001
                            c.execute("UPDATE pack_designed_deck SET status='failed', error=%s, finished_at=now() WHERE id=%s",
                                      (f"The deck could not be read: {exc}"[:300], job["id"]))
                    elif s.get("status") == "failed":
                        c.execute("UPDATE pack_designed_deck SET status='failed', error=%s, finished_at=now() WHERE id=%s",
                                  ((s.get("error") or "The agent stopped")[:300], job["id"]))
                # only the process holding the lock posts, so a deck found 'starting' was left by a stopped process
                left = c.execute("SELECT * FROM pack_designed_deck WHERE status='starting' ORDER BY started_at LIMIT 1").fetchone()
                if left:
                    _start(c, left, http)
                    return
                if c.execute("SELECT 1 FROM pack_designed_deck WHERE status='running'").fetchone():
                    return  # one deck at a time
                job = next_queued(c)
                if job:
                    _start(c, job, http)
        except httpx.HTTPError as exc:
            c.execute("UPDATE pack_designed_deck SET progress=%s WHERE status='queued'", (f"Waiting for the deck runner: {exc}"[:200],))
        finally:
            c.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))


def _loop() -> None:
    while not _stop.is_set():
        try:
            tick()
        except Exception:  # noqa: BLE001 — the loop outlives a bad pass
            logger.exception("Designed deck pass failed")
        _stop.wait(POLL_S)


def start_worker() -> None:
    """Start the queue worker (from the app's lifespan only)."""
    global _started, _thread
    if _started or os.environ.get("DESIGNED_DECKS", "1") == "0":
        return
    _started = True
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="designed-decks", daemon=True)
    _thread.start()


def stop_worker(timeout: float = 2.0) -> None:
    global _started, _thread
    _stop.set()
    if _thread is not None:
        _thread.join(timeout)
    _thread = None
    _started = False
