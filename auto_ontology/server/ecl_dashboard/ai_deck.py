# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""The PowerPoint report made by an AI agent with SlidePoise.

The figures and the narrative are the report's own (report.content: every figure from the data, the narrative
checked against it). They go to the deck runner on the host (the proxy, deck_runner.py) as a brief and a data file;
the agent the reader chose in Personalization (Codex or Claude Code) plans the deck with SlidePoise, draws each slide
with its image tool and rebuilds it as editable PowerPoint. When it is done, every number in the deck (text, tables
and chart values) is checked against the brief and the data: a deck with a number that is not there is refused and
never offered for download. Jobs and finished decks are stored (ai_deck).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import zipfile
from io import BytesIO
from typing import Any, Literal

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel

from . import data, insights, personal, report, store

router = APIRouter()
RUNNER = os.environ.get("DECK_RUNNER_URL", "http://host.docker.internal:8787")
# The deck runner on the host refuses callers without its shared secret (PROXY_TOKEN there, LLM_PROXY_TOKEN here).
_RUNNER_AUTH = {"Authorization": f"Bearer {os.environ['LLM_PROXY_TOKEN']}"} if os.environ.get("LLM_PROXY_TOKEN") else {}
POLL_S = 10
IMAGES = {"agent": "", "openai": "a connected OpenAI image-generation tool (gpt-image)",
          "gemini": "a connected Google Gemini image-generation tool"}


def _ensure() -> None:
    store._q("""
        CREATE TABLE IF NOT EXISTS ai_deck (
            id bigserial PRIMARY KEY,
            user_id text NOT NULL DEFAULT '',
            run_id text,
            agent text NOT NULL,
            params jsonb NOT NULL,
            status text NOT NULL DEFAULT 'starting',
            progress text NOT NULL DEFAULT '',
            error text,
            checks jsonb,
            pptx bytea,
            created_at timestamptz NOT NULL DEFAULT now(),
            finished_at timestamptz
        );
        ALTER TABLE ai_deck ADD COLUMN IF NOT EXISTS brief text;
        ALTER TABLE ai_deck ADD COLUMN IF NOT EXISTS payload jsonb;
    """)


# Jobs this process is following. A job the server lost track of (a restart while the agent worked) is picked up
# again when its state is asked for: the agent's run goes on on the host regardless.
_following: set[int] = set()
_follow_lock = threading.Lock()


# ---------------------------------------------------------------- the brief

def brief(c: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    """The deck's title, a readable brief and the data file, from the report's content."""
    m = c["meta"]
    title = f"{c['labels'].get('report_title', 'ECL report')} · {m['bank']} · {m['as_of_label']}"
    lines = [f"Scope: {m.get('region')}, {m.get('product')}; as of {m['as_of_label']}, compared with {m['base_label']}.",
             "", "## Executive summary", c["summary"]["headline"], *[f"- {b}" for b in c["summary"]["bullets"]], "",
             "## Key figures", *[f"- {k['label']}: {k['display']}" for k in c["kpis"]], ""]
    for name, sec in c["sections"].items():
        lines += [f"## {sec.get('title', name)}", sec.get("takeaway", ""),
                  "Chart: " + json.dumps({"type": sec["chart"]["type"], "unit": sec["chart"].get("unit"),
                                          "categories": sec["chart"]["categories"],
                                          "series": sec["chart"]["series"]}, ensure_ascii=False),
                  f"Source: {sec.get('source', '')}", ""]
    lines += ["## Recommendations", *[f"- {r['action']} (owner: {r['owner']}){' — ' + r['why'] if r.get('why') else ''}"
                                      for r in c["recommendations"]], "",
              "## Sources and method", *[f"- {s['table']}: {s['use']}" for s in c["sources"]],
              *[f"- {x['figure']}: {x['how']}" for x in c["method"]]]
    payload = {"title": title, "meta": m, "kpis": c["kpis"], "summary": c["summary"],
               "sections": {k: {"title": v.get("title"), "takeaway": v.get("takeaway"), "chart": v["chart"],
                                "table": v.get("table"), "source": v.get("source")} for k, v in c["sections"].items()},
               "recommendations": c["recommendations"], "sources": c["sources"], "method": c["method"]}
    return title, "\n".join(lines), payload


# ---------------------------------------------------------------- the check

_A_T = re.compile(r"<a:t>([^<]*)</a:t>")
_C_V = re.compile(r"<c:v>([^<]*)</c:v>")
_NUM = re.compile(r"(?<![A-Za-z0-9])[-+−]?\d[\d,]*(?:\.\d+)?")


def deck_numbers(pptx: bytes) -> tuple[list[str], list[float]]:
    """Every number written on the slides (text and tables) and every value in its charts."""
    texts, values = [], []
    with zipfile.ZipFile(BytesIO(pptx)) as z:
        for name in z.namelist():
            if re.match(r"ppt/slides/slide\d+\.xml$", name):
                xml = z.read(name).decode("utf8", "ignore")
                texts += _NUM.findall(" ".join(_A_T.findall(xml)))
            elif re.match(r"ppt/charts/chart\d+\.xml$", name):
                xml = z.read(name).decode("utf8", "ignore")
                for v in _C_V.findall(xml):
                    try:
                        values.append(float(v))
                    except ValueError:
                        pass
    return texts, values


def recheck(job_id: int) -> dict[str, Any]:
    """Check a refused deck again with the current rules (the agent's deck is kept on the host)."""
    row = store._q("SELECT id, run_id, brief, payload FROM ai_deck WHERE id=%s", (job_id,), one=True)
    with httpx.Client(base_url=RUNNER, headers=_RUNNER_AUTH, timeout=120) as http:
        pptx = http.get(f"/slidepoise/runs/{row['run_id']}/deck").content
    result = check(pptx, row["brief"], row["payload"])
    if result["ok"]:
        store._q("UPDATE ai_deck SET status='ready', error=NULL, checks=%s, pptx=%s, finished_at=now() WHERE id=%s",
                 (json.dumps(result), pptx, job_id))
    else:
        store._q("UPDATE ai_deck SET checks=%s WHERE id=%s", (json.dumps(result), job_id))
    return result


def check(pptx: bytes, text: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Refuse a deck with a number that is not in the brief or the data (page numbers and years excepted)."""
    allowed = {n.replace(",", "").replace("−", "-").lstrip("+-") for n in _NUM.findall(text + json.dumps(payload, ensure_ascii=False))}
    nums, values = deck_numbers(pptx)
    misses = sorted({n for n in (x.replace(",", "").replace("−", "-").lstrip("+-") for x in nums)
                     if n not in allowed and not (n.isdigit() and int(n) <= 40) and not re.fullmatch(r"20\d\d", n)})
    # a chart value is sound when it is one of the data's chart series, or a number the brief or the data writes
    # (a share drawn as 10.4 that the data writes as 10.4%)
    series = [float(v) for sec in payload["sections"].values() for s in sec["chart"]["series"] for v in s["values"]
              if isinstance(v, (int, float))]
    written = []
    for n in allowed:
        try:
            written.append(float(n))
        except ValueError:
            pass
    known = series + written
    bad_values = sorted({v for v in values if not any(abs(v - x) <= max(1e-6, abs(x) * 1e-3) for x in known)})
    return {"ok": not misses and not bad_values, "numbers_checked": len(nums), "chart_values_checked": len(values),
            "not_in_data": misses[:40], "chart_values_not_in_data": bad_values[:40]}


# ---------------------------------------------------------------- the job

def _set(job_id: int, **kw: Any) -> None:
    cols = ", ".join(f"{k}=%s" for k in kw)
    store._q(f"UPDATE ai_deck SET {cols} WHERE id=%s", tuple(json.dumps(v) if isinstance(v, (dict, list)) else v
                                                          for v in kw.values()) + (job_id,))


def _run(job_id: int, p: dict[str, Any], lang: str, user: str | None, agent: str, images: str) -> None:
    try:
        _set(job_id, status="writing", progress="Writing the narrative and checking its figures")
        c = report.content(p, lang, user)
        title, text, payload = brief(c)
        store._q("UPDATE ai_deck SET brief=%s, payload=%s WHERE id=%s", (text, json.dumps(payload), job_id))
        with httpx.Client(base_url=RUNNER, headers=_RUNNER_AUTH, timeout=30) as http:
            r = http.post("/slidepoise/runs", json={"agent": agent, "title": title, "brief": text, "data": payload,
                                                    "slides": 2 + len(payload["sections"]) + 1, "lang": lang,
                                                    "image_model": IMAGES.get(images, "")})
            if r.status_code == 409:
                raise RuntimeError("Another deck is being made; try again when it is ready")
            r.raise_for_status()
            run_id = r.json()["id"]
        _set(job_id, run_id=run_id, status="designing", progress=f"{agent.capitalize()} is designing the slides")
        _follow(job_id, run_id, agent, text, payload)
    except Exception as exc:  # noqa: BLE001 — a failed deck is a state the reader sees, not a crash
        store._q("UPDATE ai_deck SET status='failed', error=%s, finished_at=now() WHERE id=%s", (str(exc)[:500], job_id))
    finally:
        _following.discard(job_id)


def _follow(job_id: int, run_id: str, agent: str, text: str, payload: dict[str, Any]) -> None:
    """Wait for the agent's run, then check the deck and keep it, or refuse it."""
    with httpx.Client(base_url=RUNNER, headers=_RUNNER_AUTH, timeout=30) as http:
        while True:
            s = http.get(f"/slidepoise/runs/{run_id}").json()
            if s["status"] == "failed":
                raise RuntimeError(s.get("error") or "The agent did not finish the deck")
            if s["status"] == "done":
                break
            said = (s.get("said") or "").strip()
            _set(job_id, progress=f"{agent.capitalize()} · {s.get('seconds', 0) // 60} min · "
                                  + (said if said else "designing and building the slides"))
            time.sleep(POLL_S)
        pptx = http.get(f"/slidepoise/runs/{run_id}/deck", timeout=120).content
    result = check(pptx, text, payload)
    if not result["ok"]:
        why = ("The deck shows numbers that are not in the data, so it is not offered: "
               + ", ".join(result["not_in_data"][:8] + [str(v) for v in result["chart_values_not_in_data"][:4]]))
        store._q("UPDATE ai_deck SET status='refused', checks=%s, error=%s, finished_at=now() WHERE id=%s",
                 (json.dumps(result), why, job_id))
        return
    store._q("UPDATE ai_deck SET status='ready', progress='', checks=%s, pptx=%s, finished_at=now() WHERE id=%s",
             (json.dumps(result), pptx, job_id))


def _resume(row: dict[str, Any]) -> None:
    """Follow a job again after the server lost track of it."""
    job_id = row["id"]
    try:
        text, payload = row.get("brief"), row.get("payload")
        if not text or not payload:  # a job from before the brief was kept: the same content again
            prm = row["params"]
            p = data.params(prm.get("region", "all"), prm.get("product", "all"), prm.get("period", "qtd"), None)
            _, text, payload = brief(report.content(p, prm.get("lang", "en"), row.get("user_id") or None))
        _follow(job_id, row["run_id"], row["agent"], text, payload)
    except Exception as exc:  # noqa: BLE001
        store._q("UPDATE ai_deck SET status='failed', error=%s, finished_at=now() WHERE id=%s", (str(exc)[:500], job_id))
    finally:
        _following.discard(job_id)


class DeckIn(BaseModel):
    region: str = "all"
    product: str = "all"
    period: Literal["mom", "3m", "qtd", "ytd"] = "qtd"
    lang: Literal["en", "ar"] = "en"


_COLS = "id, run_id, agent, params, status, progress, error, checks, created_at, finished_at, (pptx IS NOT NULL) AS has_file"


@router.post("/ecl-dashboard/report/ai-deck")
async def start(body: DeckIn, request: Request) -> dict:
    user = request.headers.get(report.USER_HEADER) or None

    def go():
        _ensure()
        s = personal.settings(user)
        agent, images = s.get("slide_agent", "codex"), s.get("slide_images", "agent")
        p = data.params(body.region, body.product, body.period, None)
        row = store._q(f"INSERT INTO ai_deck (user_id, agent, params) VALUES (%s,%s,%s) RETURNING {_COLS}",
                       (user or "", agent, json.dumps(body.model_dump())), one=True)
        _following.add(row["id"])
        threading.Thread(target=_run, args=(row["id"], p, body.lang, user, agent, images), daemon=True).start()
        return row

    return insights.jsonable(await run_in_threadpool(go))


@router.get("/ecl-dashboard/report/ai-deck/{job_id}")
async def get(job_id: int) -> dict:
    def go():
        _ensure()
        row = store._q(f"SELECT {_COLS} FROM ai_deck WHERE id=%s", (job_id,), one=True)
        if not row:
            raise HTTPException(404, "No such deck")
        if row["status"] == "designing" and row["run_id"]:
            with _follow_lock:
                lost = job_id not in _following
                if lost:
                    _following.add(job_id)
            if lost:
                full = store._q("SELECT id, run_id, agent, params, brief, payload, user_id FROM ai_deck WHERE id=%s",
                                (job_id,), one=True)
                threading.Thread(target=_resume, args=(full,), daemon=True).start()
        return row

    return insights.jsonable(await run_in_threadpool(go))


@router.get("/ecl-dashboard/report/ai-deck/{job_id}/file")
async def file(job_id: int) -> Response:
    row = await run_in_threadpool(store._q, "SELECT pptx, created_at FROM ai_deck WHERE id=%s AND status='ready'", (job_id,), True)
    if not row or not row["pptx"]:
        raise HTTPException(404, "The deck is not ready")
    return Response(bytes(row["pptx"]), media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    headers={"Content-Disposition": f'attachment; filename="ECL-report-{job_id}.pptx"'})


@router.get("/ecl-dashboard/report/ai-deck-agents")
async def agents() -> dict:
    """Which agents can make decks on the host, for Personalization."""
    try:
        async with httpx.AsyncClient(base_url=RUNNER, headers=_RUNNER_AUTH, timeout=5) as http:
            return (await http.get("/slidepoise/agents")).json()
    except Exception:  # noqa: BLE001
        return {"codex": False, "claude": False, "slidepoise": False, "error": "The deck runner on the host is not reachable"}
