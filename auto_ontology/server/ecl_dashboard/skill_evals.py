# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Automated tests for the skills (AI Insights, report narrative, Canvas writing), on the caller's own organisation.

The cases come from the organisation itself, so every organisation gets the same tests on its own data:
  - AI Insights: a tile of each of its first dashboards (and the first one again in Arabic), analysed by the same
    generator as the dashboard's Analyse pop-up (packs/insights);
  - report: the storyline of its first dashboard (the slides of the PowerPoint export), its titles and takeaways
    rewritten in the person's report skill;
  - Canvas: a wordy paragraph made of its own headline figures, shortened, and a question about it answered.
A case is run with the person's current skill and checked twice:
  - in code: every figure is in the data, the shape is right (a short headline with its figure, three
    findings, an owner per action, the right language), no filler;
  - by a judge (a different model from the writer) against a rubric of what makes a good result for that skill,
    each dimension 1 to 5 with its reason, thinking before it scores.
A case passes when every code check passes and every judged dimension is at least 4 with a mean of at least
4.2. Runs and results are stored per organisation, so the Tests page shows the latest run per skill and what failed.
The thresholds are this app's choice (from the eval practice of Anthropic, promptfoo and DeepEval), not a
standard.
"""

from __future__ import annotations

import json
import re
import threading
import time
from typing import Any, Literal

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from auto_ontology.server import tenancy, workspace
from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output

from . import canvas, insights, personal, store

router = APIRouter()

Skill = Literal["insights", "report", "canvas"]
SKILLS: tuple[str, ...] = ("insights", "report", "canvas")
PASS_MIN, PASS_MEAN = 4, 4.2
_ready = False


def cases(t: tenancy.Tenant, uid: str | None = None) -> dict[str, list[dict[str, Any]]]:
    """The cases of each skill for this organisation, from its own dashboards (no figures yet: those are read when
    a case runs)."""
    from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415

    out: dict[str, list[dict[str, Any]]] = {k: [] for k in SKILLS}
    try:
        pack = D.pack_for(t)
        dashes = D.visible_dashboards(t, pack, uid)
    except Exception:  # noqa: BLE001 — an organisation without dashboards has no skill cases yet
        return out
    profile = t.profile or {}
    # three tiles: the first of each dashboard, then the next ones of the same dashboards
    per = [[x for x in d.get("tiles", []) if D.applies(x, profile) and x.get("type") not in ("kpis", "forecast") and x.get("sql")]
           for d in dashes]
    for i in range(max((len(p) for p in per), default=0)):
        for d, tiles in zip(dashes, per):
            if i < len(tiles) and len(out["insights"]) < 3:
                tile = tiles[i]
                out["insights"].append({"id": f"ins-{d['id']}-{tile['id']}-en", "dashboard": d["id"], "tile": tile["id"], "lang": "en",
                                        "label": f"{tile.get('title') or tile['id']} ({d['title']}), English"})
    if out["insights"]:
        first = out["insights"][0]
        out["insights"].append({**first, "id": first["id"][:-3] + "-ar", "label": first["label"].replace(", English", ", Arabic"),
                                "lang": "ar"})
    if dashes:
        out["report"].append({"id": f"rep-{dashes[0]['id']}-en", "label": f"Report storyline of {dashes[0]['title']}, English",
                              "dashboard": dashes[0]["id"], "lang": "en"})
        out["canvas"] = [
            {"id": "can-shorten", "label": "Shorten a paragraph and keep its figures", "mode": "rewrite"},
            {"id": "can-answer", "label": "Answer a question about the page", "mode": "answer"},
        ]
    return out


RUBRIC: dict[str, list[tuple[str, str]]] = {
    "insights": [
        ("so_what_first", "The headline leads with the most material fact for this tile's focus and its figure, compared with something (the previous period, a target, the rest)."),
        ("drivers", "Movements are attributed to named drivers (a site, product, unit or cause) with their share where the data gives it; no 'various factors'."),
        ("materiality", "Severity, order and wording match how material the facts are for this tile's focus; nothing is dramatised, nothing material to this tile is missed."),
        ("actionable", "Each action is concrete (what to decide or check, on which name) and has one fitting owner."),
        ("concise", "Short, plain business language; no filler, no repetition."),
    ],
    "report": [
        ("message_titles", "Every slide title is a full sentence that carries its figure, one message each."),
        ("executive_summary", "The first slide's title and takeaway tell a manager what happened and what it means."),
        ("concise", "No filler; readable without a presenter; nothing repeated across slides."),
    ],
    "canvas": [
        ("does_the_task", "It does exactly what the instruction asks (a shorter rewrite, or an answer to the question) and no more."),
        ("meaning_and_figures", "The meaning is kept and every figure is quoted exactly as the page gives it."),
        ("brief", "Brief and clear: a rewrite shorter than the original; an answer in two or three sentences that points to where it comes from."),
    ],
}
ARABIC_DIMENSION = ("arabic", "Natural business Arabic as the organisation's own management team writes it, not a literal translation.")

FILLER = insights.FILLER
_ARABIC = re.compile(r"[؀-ۿ]")
_LATIN = re.compile(r"[A-Za-z]")


def _ensure() -> None:
    global _ready
    if _ready:
        return
    store._q("""
        CREATE TABLE IF NOT EXISTS skill_eval_run (
            id bigserial PRIMARY KEY,
            skill text NOT NULL,
            skill_hash text NOT NULL DEFAULT '',
            user_id text NOT NULL DEFAULT '',
            status text NOT NULL DEFAULT 'running',
            passed int NOT NULL DEFAULT 0,
            total int NOT NULL DEFAULT 0,
            error text,
            started_at timestamptz NOT NULL DEFAULT now(),
            finished_at timestamptz
        );
        CREATE TABLE IF NOT EXISTS skill_eval_result (
            id bigserial PRIMARY KEY,
            run_id bigint NOT NULL,
            case_id text NOT NULL,
            label text NOT NULL,
            passed boolean NOT NULL,
            checks jsonb NOT NULL,
            judge jsonb,
            output jsonb,
            seconds real
        );
        CREATE INDEX IF NOT EXISTS skill_eval_result_run ON skill_eval_result (run_id);
    """)
    # a run belongs to the organisation of the person who started it (results through their run)
    with psycopg.connect(store._dsn("ecl_narrator"), autocommit=True) as conn:
        workspace.add_tenant_column(conn, "skill_eval_run", "user_id")
        conn.execute("ALTER TABLE skill_eval_run ALTER COLUMN tenant_id SET NOT NULL")
        conn.execute("CREATE INDEX IF NOT EXISTS skill_eval_run_tenant ON skill_eval_run (tenant_id, skill, id DESC)")
    _ready = True


# ---------------------------------------------------------------- the judge

class Score(BaseModel):
    dimension: str
    score: int = Field(ge=1, le=5)
    reason: str = Field(description="One sentence: why this score, naming the part of the output")


class Verdict(BaseModel):
    reasoning: str = Field(description="Think first: go through the output against each criterion")
    scores: list[Score]


JUDGE = """You grade the output of an AI analyst working on the data of {org}, strictly.
Whose data it is: {brief}
Score each criterion from 1 (poor) to 5 (excellent); 4 means good enough to show the management team without edits.
Judge only what is written; the figures were already checked against the data in code, so do not re-check arithmetic.
Criteria:
{criteria}"""


def _judge(t: tenancy.Tenant, skill: str, case: dict[str, Any], task: str, output: str) -> dict[str, Any]:
    dims = list(RUBRIC[skill]) + ([ARABIC_DIMENSION] if case.get("lang") == "ar" else [])
    llm = get_llm_client(model=insights.SLIDES_MODEL, max_tokens=2048)
    v = invoke_with_structured_output(llm, [
        SystemMessage(content=JUDGE.format(org=t.display_name, brief=workspace.brief(t),
                                           criteria="\n".join(f"- {d}: {t_}" for d, t_ in dims))),
        HumanMessage(content=f"TASK GIVEN TO THE ANALYST:\n{task}\n\nOUTPUT:\n{output}\n\n"
                             f"Score these dimensions exactly: {', '.join(d for d, _ in dims)}."),
    ], Verdict)
    if v is None:
        return {"ok": False, "error": "The judge gave no usable verdict", "scores": []}
    wanted = {d for d, _ in dims}
    scores = [s.model_dump() for s in v.scores if s.dimension in wanted]
    missing = wanted - {s["dimension"] for s in scores}
    mean = sum(s["score"] for s in scores) / len(scores) if scores else 0
    ok = not missing and all(s["score"] >= PASS_MIN for s in scores) and mean >= PASS_MEAN
    return {"ok": ok, "mean": round(mean, 2), "scores": scores, "missing": sorted(missing), "model": "Claude Opus 5.5"}


def _check(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "pass": bool(ok), "detail": detail}


def _language(text: str, lang: str) -> dict[str, Any]:
    ar, la = len(_ARABIC.findall(text)), len(_LATIN.findall(text))
    if lang == "ar":
        return _check("Written in Arabic", ar > 3 * la, f"{ar} Arabic and {la} Latin letters")
    return _check("Written in English", ar == 0, f"{ar} Arabic letters")


# ---------------------------------------------------------------- the cases

def _run_insights(t: tenancy.Tenant, case: dict[str, Any], user: str) -> tuple[list, str, str, dict]:
    from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415
    from auto_ontology.server.packs import insights as PI  # noqa: PLC0415

    skill = personal.skill_text(user, "insights")
    pack = D.pack_for(t)
    period = D.default_period(pack)
    dash = D.dashboard(t, case["dashboard"], period, {}, user)
    tile = next((x for x in dash["tiles"] if x.get("id") == case["tile"]), None)
    if tile is None or not tile.get("rows"):
        raise RuntimeError("This tile has no rows to analyse for the current period")
    raw = next((x for d in pack["dashboards"] if d["id"] == case["dashboard"] for x in d.get("tiles", []) if x.get("id") == case["tile"]), None)
    extra = PI.extra_evidence(t, raw, D.tile_values(t, pack, period, {}, user), pack) if raw else []
    out = PI.generate(t, dash, tile, "the whole organisation", case["lang"], skill, extra)  # written now, never a stored one
    parts = [out["headline"]] + out["findings"] + out["actions"]
    text = "\n".join([out["headline"]["text"]] + [f"- [{f['severity']}] {f['title']}: {f['text']}" for f in out["findings"]]
                     + [f"- {a['owner']}: {a['text']}" for a in out["actions"]])
    head = out["headline"]["text"]
    filler = sorted({m.group(0).lower() for m in FILLER.finditer(text)})
    owners = [a.get("owner") or "" for a in out["actions"]]
    checks = [
        _check("Every figure is in the data", all(x["grounded"] for x in parts),
               ", ".join(n for x in parts for n in x.get("ungrounded_numbers", [])) or "all figures found"),
        _check("Three findings", len(out["findings"]) == 3, f"{len(out['findings'])} findings"),
        _check("Headline carries a figure", bool(re.search(r"\d", head)), head),
        _check("No filler", not filler, ", ".join(filler) or "none"),
        _check("Every action has one owner", bool(owners) and all(o.strip() and o.strip().lower() != "management" for o in owners),
               ", ".join(owners) or "no actions"),
        _language(text, case["lang"]),
    ]
    if case["lang"] == "en":
        n = len(head.split())
        checks.insert(3, _check("Headline of at most 18 words", n <= 18, f"{n} words"))
    task = (f"Write the AI analysis of the dashboard tile '{tile.get('title')}' on the dashboard '{dash['title']}' "
            f"in {'Arabic' if case['lang'] == 'ar' else 'English'}: a headline, three findings and actions with owners, "
            f"following this house style:\n{skill}")
    return checks, task, text, {"headline": head, "attempts": out["attempts"], "seconds": out["seconds"]}


def _run_report(t: tenancy.Tenant, case: dict[str, Any], user: str) -> tuple[list, str, str, dict]:
    """The storyline of the dashboard's PowerPoint export (packs/reports), rewritten in the person's report skill.
    A rewrite is kept only when every figure in it is in that slide's facts, so a slide that kept its computed text
    is a slide whose rewrite failed."""
    from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415
    from auto_ontology.server.packs import deck as DK  # noqa: PLC0415
    from auto_ontology.server.packs import reports as R  # noqa: PLC0415

    skill = personal.skill_text(user, "report")
    pack = D.pack_for(t)
    dash = D.dashboard(t, case["dashboard"], None, {}, user)
    scope = D.period_label(pack, dash["period"])
    stories = [DK.story_for(x, scope) for x in dash["tiles"]
               if x.get("rows") and x.get("type") != "forecast" and x.get("source") != "forecast"][:6]
    if not stories:
        raise RuntimeError("The dashboard has no rows for the current period")
    before = [(s.title, s.takeaway) for s in stories]
    done = R.narrate(stories, skill)
    text = "\n".join(f"Slide {i + 1}: {s.title}\nTakeaway: {s.takeaway}" for i, s in enumerate(stories))
    filler = sorted({m.group(0).lower() for m in FILLER.finditer(text)})
    kept = [i + 1 for i, s in enumerate(stories) if (s.title, s.takeaway) == before[i]]
    checks = [
        _check("Every slide rewritten with its figures from the data", done == len(stories),
               f"{done} of {len(stories)} slides" + (f"; kept the computed text on slide {', '.join(map(str, kept))}" if kept else "")),
        _check("The first title carries a figure", bool(re.search(r"\d", stories[0].title)), stories[0].title),
        _check("Every slide has a takeaway", all(s.takeaway.strip() for s in stories),
               ", ".join(str(i + 1) for i, s in enumerate(stories) if not s.takeaway.strip()) or "all"),
        _check("No filler", not filler, ", ".join(filler) or "none"),
        _language(text, case["lang"]),
    ]
    task = (f"Rewrite the slide titles and takeaways of the report on the dashboard '{dash['title']}' ({scope}), using only "
            f"each slide's facts, following this house style:\n{skill}\n\nThe slides' facts:\n"
            + "\n".join(f"Slide {i + 1}: " + " / ".join(s.facts) for i, s in enumerate(stories)))
    return checks, task, text, {"slides": len(stories), "rewritten": done}


def _paragraph(t: tenancy.Tenant, user: str) -> tuple[str, str]:
    """A deliberately wordy paragraph of the organisation's own headline figures (as its dashboards show them), and
    the label of the first one."""
    f = workspace.facts(t, user)
    lines = [x for d in f.get("dashboards") or [] for x in d.get("headline") or []]
    figs = []
    for line in lines:
        label, _, value = line.partition(": ")
        value = value.split(" (")[0].strip()
        if label and value and value != "—" and re.search(r"\d", value):
            figs.append((label.strip(), value))
        if len(figs) == 3:
            break
    if len(figs) < 2:
        raise RuntimeError("The dashboards have too few headline figures for this case")
    first = figs[0]
    rest = ", while ".join(f"{lab[:1].lower() + lab[1:] if not lab[:2].isupper() else lab} comes to {v}" for lab, v in figs[1:])
    para = ("As we look at the figures for this period at this point in time, it is worth considering that "
            f"{first[0][:1].lower() + first[0][1:] if not first[0][:2].isupper() else first[0]} amounts to {first[1]}, "
            f"and this is set against the other figures in the sense that {rest}, which is what the dashboards show.")
    return para, first[0]


def _run_canvas(t: tenancy.Tenant, case: dict[str, Any], user: str) -> tuple[list, str, str, dict]:
    para, first = _paragraph(t, user)
    instruction = ("Make this paragraph shorter and clearer for the management team; keep every figure."
                   if case["mode"] == "rewrite" else f"What is the {first}, and where on this page does it come from?")
    space = canvas.personal_space(user)
    page = store._q("INSERT INTO page (space_id, title, created_by, updated_by, text) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                    (space["id"], "Skill test (temporary)", user, user, "Headline figures\n" + para), one=True)
    try:
        body = canvas.AgentIn(mode=case["mode"], instruction=instruction, selection=para if case["mode"] == "rewrite" else "")
        out = canvas.run_agent(page["id"], user, body)
    finally:
        store._q("DELETE FROM page WHERE id=%s", (page["id"],))
    text = out["text"]
    checks = [_check("Every figure is in the page or the data", out["grounded"], ", ".join(out["ungrounded_numbers"]) or "all figures found")]
    if case["mode"] == "rewrite":
        new = insights._nums(text) - insights._nums(para)
        checks += [
            _check("A rewrite of the selection", out["kind"] == "rewrite", out["kind"]),
            _check("Shorter than the original", len(text) < len(para), f"{len(text)} vs {len(para)} characters"),
            _check("Keeps the figures, adds none", not new and insights._nums(para) <= insights._nums(text),
                   f"added: {', '.join(sorted(new)) or 'none'}; dropped: {', '.join(sorted(insights._nums(para) - insights._nums(text))) or 'none'}"),
        ]
    else:
        sentences = len([s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s])
        checks += [_check("An answer", out["kind"] == "answer", out["kind"]),
                   _check("Two or three sentences", sentences <= 4, f"{sentences} sentences")]
    skill = personal.skill_text(user, "canvas")
    task = (f"In a shared page whose text is:\nHeadline figures\n{para}\n\nInstruction: {instruction}"
            + ("\nSelected text: the whole paragraph." if case["mode"] == "rewrite" else "")
            + f"\nHouse style:\n{skill}")
    return checks, task, text, {"kind": out["kind"], "attempts": out["attempts"]}


RUNNERS = {"insights": _run_insights, "report": _run_report, "canvas": _run_canvas}


def run(t: tenancy.Tenant, skill: str, user: str, run_id: int, todo: list[dict[str, Any]]) -> None:
    passed = 0
    try:
        for case in todo:
            started = time.time()
            try:
                checks, task, text, meta = RUNNERS[skill](t, case, user)
                judge = _judge(t, skill, case, task, text)
                ok = all(c["pass"] for c in checks) and judge["ok"]
            except Exception as exc:  # noqa: BLE001 — a failing case is a result, not a crash
                detail = exc.detail if isinstance(exc, HTTPException) else str(exc)
                checks, judge, text, meta, ok = [_check("Ran without an error", False, f"{type(exc).__name__}: {detail}")], None, "", {}, False
            passed += ok
            store._q("INSERT INTO skill_eval_result (run_id, case_id, label, passed, checks, judge, output, seconds) "
                     "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                     (run_id, case["id"], case["label"], ok, json.dumps(checks), json.dumps(judge),
                      json.dumps({"text": text, **meta}, default=str), round(time.time() - started, 1)))
            store._q("UPDATE skill_eval_run SET passed=%s WHERE id=%s", (passed, run_id))
        store._q("UPDATE skill_eval_run SET status='done', finished_at=now() WHERE id=%s", (run_id,))
    except Exception as exc:  # noqa: BLE001
        store._q("UPDATE skill_eval_run SET status='error', error=%s, finished_at=now() WHERE id=%s", (str(exc), run_id))


# ---------------------------------------------------------------- the API (registered before the test cases' routes)

def _who(request: Request) -> tuple[tenancy.Tenant, str]:
    uid = request.headers.get(tenancy.USER_HEADER)
    if not uid:
        raise HTTPException(401, "Sign in to run skill tests")
    return workspace.tenant_of(uid), uid


class RunIn(BaseModel):
    skill: Skill


@router.post("/tests/skill-evals/run")
async def start(body: RunIn, request: Request) -> dict:
    t, user = _who(request)

    def go():
        _ensure()
        todo = cases(t, user)[body.skill]
        if not todo:
            raise HTTPException(409, "Your organisation has no dashboards to test this skill on yet")
        busy = store._q("SELECT id FROM skill_eval_run WHERE tenant_id=%s AND skill=%s AND status='running' "
                        "AND started_at > now() - interval '20 minutes'", (t.tenant_id, body.skill), one=True)
        if busy:
            return {"id": busy["id"], "already_running": True}
        row = store._q("INSERT INTO skill_eval_run (tenant_id, skill, skill_hash, user_id, total) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                       (t.tenant_id, body.skill, personal.skill_hash(user, body.skill) or "", user, len(todo)), one=True)
        threading.Thread(target=run, args=(t, body.skill, user, row["id"], todo), daemon=True).start()
        return {"id": row["id"], "already_running": False}

    return await run_in_threadpool(go)


@router.get("/tests/skill-evals")
async def latest(request: Request) -> dict:
    """The latest run of each skill in the caller's organisation with its results, the cases and the rubric."""
    t, user = _who(request)

    def go():
        _ensure()
        all_cases = cases(t, user)
        out = {}
        for skill in SKILLS:
            r = store._q("SELECT * FROM skill_eval_run WHERE tenant_id=%s AND skill=%s ORDER BY id DESC LIMIT 1",
                         (t.tenant_id, skill), one=True)
            results = store._q("SELECT case_id, label, passed, checks, judge, output, seconds FROM skill_eval_result "
                               "WHERE run_id=%s ORDER BY id", (r["id"],)) if r else []
            out[skill] = {"run": r, "results": results,
                          "cases": [{"id": c["id"], "label": c["label"]} for c in all_cases[skill]],
                          "rubric": [{"dimension": d, "text": t_} for d, t_ in RUBRIC[skill]]}
        return {"organisation": t.display_name, "skills": out,
                "pass_rule": f"every code check passes, every judged dimension ≥ {PASS_MIN}, mean ≥ {PASS_MEAN}"}

    return insights.jsonable(await run_in_threadpool(go))
