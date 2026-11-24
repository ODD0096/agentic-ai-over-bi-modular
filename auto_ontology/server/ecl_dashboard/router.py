"""ECL risk dashboard API and chat suggestions."""

from __future__ import annotations

from typing import Literal

import json
import os
import re
import threading

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from . import dash_versions, data, insights, openui, personal, store

router = APIRouter()

# Have the empty chat's starter questions ready before the first visitor asks for them.
threading.Thread(target=lambda: insights.warm_starters(), daemon=True).start()
Period = Literal["mom", "3m", "qtd", "ytd"]


def _p(region: str, product: str, period: Period, asof: str | None, request: Request | None = None):
    try:
        p = data.params(region, product, period, asof)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(503, f"ECL data is not reachable: {exc}") from exc
    if request is not None:  # the reader's risk thresholds (their own, or the organisation's policy)
        p["thresholds"] = personal.thresholds(request.headers.get("x-auto-ontology-user-id"))
    return p


@router.get("/ecl-dashboard/filters")
async def filters() -> dict:
    return insights.jsonable(await run_in_threadpool(data.filters))


@router.get("/ecl-dashboard/overview")
async def overview(region: str = "all", product: str = "all", period: Period = "qtd", asof: str | None = None,
                   request: Request = None) -> dict:
    p = await run_in_threadpool(_p, region, product, period, asof, request)
    return insights.jsonable(await run_in_threadpool(data.overview, p))


@router.get("/ecl-dashboard/entity")
async def entity(region: str = "all", product: str = "all", period: Period = "qtd", asof: str | None = None,
                 request: Request = None) -> dict:
    p = await run_in_threadpool(_p, region, product, period, asof, request)

    def build():
        return {"params": data.overview(p)["params"], "kpis": data.kpis(p), "trend": data.trend(p),
                "stage_trend": data.stage_trend(p)}

    return insights.jsonable(await run_in_threadpool(build))


@router.get("/ecl-dashboard/insights")
async def get_insights(region: str = "all", product: str = "all", period: Period = "qtd", asof: str | None = None,
                       tile: str = "overview", refresh: bool = False, lang: str = "en", request: Request = None) -> dict:
    p = await run_in_threadpool(_p, region, product, period, asof, request)
    uid = request.headers.get("x-auto-ontology-user-id") if request else None
    try:
        return insights.jsonable(await run_in_threadpool(insights.get, p, tile, refresh, "ar" if lang == "ar" else "en", uid))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"Insight generation failed: {exc}") from exc


class HistoryItem(BaseModel):
    question: str
    answer: str | None = None


class SuggestRequest(BaseModel):
    history: list[HistoryItem] = []
    count: int = 4
    lang: str = "en"


@router.post("/chat-suggestions")
async def chat_suggestions(req: SuggestRequest, request: Request) -> dict:
    from auto_ontology.server import tenancy  # noqa: PLC0415
    from auto_ontology.server.packs import home  # noqa: PLC0415

    tenant = await run_in_threadpool(tenancy.require, request)
    if tenant.dashboard_kind != "ecl":  # any other organisation: questions from its own catalog
        try:
            return await run_in_threadpool(home.suggest, tenant, [h.model_dump() for h in req.history], max(1, min(req.count, 6)))
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(502, f"Suggestion generation failed: {exc}") from exc
    try:
        return await run_in_threadpool(insights.suggest, [h.model_dump() for h in req.history], max(1, min(req.count, 6)),
                                     "ar" if req.lang == "ar" else "en")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"Suggestion generation failed: {exc}") from exc


# ---------------------------------------------------------------- OpenUI: custom dashboards


@router.get("/ecl-dashboard/datasets")
async def datasets(region: str = "all", product: str = "all", period: Period = "qtd", asof: str | None = None) -> dict:
    p = _p(region, product, period, asof)
    return insights.jsonable(await run_in_threadpool(data.dashboard_datasets, p))


@router.get("/ecl-dashboard/custom")
async def custom_list() -> list:
    return insights.jsonable(await run_in_threadpool(store.dashboards))


@router.delete("/ecl-dashboard/custom/{dash_id}")
async def custom_delete(dash_id: int) -> dict:
    await run_in_threadpool(store.dashboard_delete, dash_id)
    return {"deleted": dash_id}


# ---------------------------------------------------------------- versions and approval of custom dashboards

def _who(request: Request) -> str:
    return request.headers.get("x-auto-ontology-user-id") or ""


@router.get("/ecl-dashboard/custom/{dash_id}/versions")
async def custom_versions(dash_id: int) -> dict:
    def go():
        dash = store.dashboard_get(dash_id)
        if not dash:
            raise HTTPException(404, "No such dashboard")
        dash_versions.backfill(dash)
        return {"versions": dash_versions.history(dash_id), "pending": dash_versions.pending(dash_id)}

    return insights.jsonable(await run_in_threadpool(go))


@router.get("/ecl-dashboard/custom/{dash_id}/versions/{version_id}")
async def custom_version(dash_id: int, version_id: int) -> dict:
    v = await run_in_threadpool(dash_versions.get, dash_id, version_id)
    if not v:
        raise HTTPException(404, "No such version")
    return insights.jsonable(v)


class Decision(BaseModel):
    action: Literal["approve", "reject", "restore"]


@router.post("/ecl-dashboard/custom/{dash_id}/versions/{version_id}")
async def custom_decide(dash_id: int, version_id: int, body: Decision, request: Request) -> dict:
    """Approve or reject a proposed change, or restore an earlier version (itself recorded as a new version)."""
    user = _who(request)

    def go():
        dash = store.dashboard_get(dash_id)
        v = dash_versions.get(dash_id, version_id)
        if not dash or not v:
            raise HTTPException(404, "No such dashboard or version")
        if body.action in ("approve", "reject"):
            if v["status"] != "pending":
                raise HTTPException(409, "This change is no longer waiting for approval")
            if body.action == "reject":
                dash_versions.decide(version_id, "rejected", user)
                return {"record": dash, "version": dash_versions.get(dash_id, version_id)}
            # it was proposed against what the dashboard showed then; refuse if the dashboard moved on since
            base = store._q("SELECT source FROM custom_dashboard_version WHERE dashboard_id=%s AND status='applied' "
                            "AND no < %s ORDER BY no DESC LIMIT 1", (dash_id, v["no"]), one=True)
            if base and base["source"] != dash["source"]:
                raise HTTPException(409, "The dashboard changed after this was proposed: ask for the change again")
            rec = store.dashboard_save(v["name"], dash["prompt"], v["source"], dash_id)
            dash_versions.decide(version_id, "applied", user)
            return {"record": rec, "version": dash_versions.get(dash_id, version_id)}
        # restore: an explicit choice from the history, so it is applied as a new version
        changes = dash_versions.diff(dash["source"], v["source"])
        rec = store.dashboard_save(v["name"], dash["prompt"], v["source"], dash_id)
        new = dash_versions.add(dash_id, v["name"], v["source"], f"Restored version {v['no']}", "restore", changes, "applied", user)
        return {"record": rec, "version": new}

    return insights.jsonable(await run_in_threadpool(go))


@router.get("/ecl-dashboard/my-prompts")
async def my_dashboard_prompts(request: Request) -> list:
    """Every dashboard request the reader made (Personalization shows them; the next composition uses them)."""
    return insights.jsonable(await run_in_threadpool(dash_versions.my_prompts, _who(request)))


class StreamRequest(BaseModel):
    kind: Literal["dashboard", "edit", "answer"]
    system: str
    request: str
    dashboard_id: int | None = None
    message_id: str | None = None
    rows: list[dict] | None = None


def _ndjson(events):
    for ev in events:
        yield json.dumps(ev, default=str) + "\n"


CHART_COMPONENT = {"bar": "Bars", "line": "Line", "area": "Line", "donut": "Donut", "pie": "Donut", "table": "Table"}
CHART_NOTE = {"bar": "Bar chart chosen based on your preference.", "line": "Line chart chosen based on your preference.",
              "area": "Line chart chosen based on your preference.", "donut": "Donut chart chosen based on your preference.",
              "pie": "Donut chart chosen based on your preference.", "table": "Table chosen based on your preference."}


@router.post("/openui/stream")
def openui_stream(req: StreamRequest, request: Request):
    """Compose a page while the model writes it (NDJSON events), then check and store it."""

    def run():
        try:
            if req.kind == "answer":
                rows = (req.rows or [])[:200]
                if not rows or not req.message_id:
                    yield {"t": "error", "message": "No rows to compose a page from"}
                    return
                fields = {k for r in rows for k in r.keys()}
                nums = [k for k in rows[0] if isinstance(rows[0][k], (int, float))]
                dates = [k for k in rows[0] if isinstance(rows[0][k], str) and re.match(r"^\d{4}-\d{2}-\d{2}", rows[0][k])]
                shape = (f"Shape: {len(rows)} rows; numeric columns: {', '.join(nums) or 'none'}; "
                         f"date columns: {', '.join(dates) or 'none'}; other columns: "
                         f"{', '.join(k for k in rows[0] if k not in nums and k not in dates) or 'none'}.")
                context = ("The rows that answer the question:\n" + openui.describe_rows({"answer": rows[:3]}) + "\n" + shape)
                # a remembered chart preference (Memory, MEM-01): used when the data allows it, and said so (MEM-02)
                mem = personal.chart_memory(request.headers.get("x-auto-ontology-user-id"), "chat")
                comp = CHART_COMPONENT.get(mem["value"]) if mem else None
                if comp and len(rows) > 1:
                    context += (f"\nThe reader prefers {mem['value']} charts (a remembered preference). If this data can be "
                                f"shown with {comp}, use {comp} for the visual.")
                for ev in openui.stream(req.system, req.request, context, {"answer"}, fields, max_parts=2):
                    if ev["t"] == "final":
                        applied = []
                        if comp and len(rows) > 1 and re.search(rf"\b{comp}\(", ev["source"]):
                            applied = [{"scope": mem["scope"], "id": mem["id"], "note": CHART_NOTE[mem["value"]]}]
                            personal.mark_applied(mem["scope"], [mem["id"]])
                        owner = (request.headers.get("x-auto-ontology-user-id") or "").strip() or None
                        store.chat_page_save(req.message_id, req.request, ev["source"], owner)
                        store._q("UPDATE chat_page SET applied=%s WHERE message_id=%s AND owner IS NOT DISTINCT FROM %s",
                                 (json.dumps(applied), req.message_id, owner))
                        ev = {**ev, "t": "done", "applied": applied}
                    yield ev
                return
            sample = data.dashboard_datasets(data.params("all", "all", "qtd", None))
            fields = {k for rows in sample.values() for r in rows[:1] for k in r.keys()}
            context = ("This is a custom dashboard of an IFRS 9 ECL portfolio. The datasets, with their first row:\n"
                       + openui.describe_rows(sample))
            user = request.headers.get("x-auto-ontology-user-id") or ""
            # the reader's own earlier requests that they kept: their taste in dashboards (Personalization)
            earlier = dash_versions.recent_prompts(user) if user else []
            if earlier:
                context += ("\nThe reader's earlier dashboard requests, newest first (follow their taste where it fits):\n"
                            + "\n".join(f"- {p}" for p in earlier))
            current = None
            prior = store.dashboard_get(req.dashboard_id) if req.dashboard_id else None
            if req.kind == "edit":
                if not prior:
                    yield {"t": "error", "message": "No such dashboard"}
                    return
                current = prior["source"]
            for ev in openui.stream(req.system, req.request, context, {"ecl_dataset"}, fields, current):
                if ev["t"] == "final":
                    title = re.search(r'Page\(\s*"([^"]*)"', ev["source"])
                    name = title.group(1) if title else req.request[:60]
                    if prior:
                        # a change to an existing dashboard: adding is applied, altering or removing waits for approval
                        dash_versions.backfill(prior)
                        changes = dash_versions.diff(prior["source"], ev["source"])
                        kind = "edit" if req.kind == "edit" else "recompose"
                        if dash_versions.needs_approval(changes):
                            v = dash_versions.add(prior["id"], name, ev["source"], req.request, kind, changes, "pending", user)
                            ev = {**ev, "t": "done", "record": prior, "pending": {**v, "source": ev["source"]}}
                        else:
                            rec = store.dashboard_save(name, prior["prompt"], ev["source"], prior["id"])
                            v = dash_versions.add(prior["id"], name, ev["source"], req.request, kind, changes, "applied", user)
                            ev = {**ev, "t": "done", "record": rec, "version": v}
                    else:
                        rec = store.dashboard_save(name, req.request, ev["source"], None)
                        v = dash_versions.add(rec["id"], name, ev["source"], req.request, "create",
                                              dash_versions.diff("", ev["source"]), "applied", user)
                        ev = {**ev, "t": "done", "record": rec, "version": v}
                yield ev
        except Exception as exc:  # noqa: BLE001
            yield {"t": "error", "message": f"{type(exc).__name__}: {exc}"}

    return StreamingResponse(_ndjson(run()), media_type="application/x-ndjson")


@router.get("/openui/answer/{message_id}")
async def openui_answer(message_id: str, request: Request) -> dict:
    """The composed page of one of the caller's own answers (roadmap spec 0.3). Another person's answer is 404; one
    not composed yet, or stored before owners were kept, reads as not composed (the reader's view composes it again
    and stores it as theirs)."""
    uid = (request.headers.get("x-auto-ontology-user-id") or "").strip()
    if not uid:
        raise HTTPException(401, "Sign in first.")
    personal._ensure()  # the applied column
    hit = await run_in_threadpool(store._q, "SELECT source, applied, owner FROM chat_page WHERE message_id=%s",
                                  (message_id,), True)
    if not hit or hit.get("owner") is None:  # not composed yet: an ordinary answer, not an error
        return {"source": None, "applied": []}
    if hit["owner"] != uid:
        raise HTTPException(404, "Not found.")
    return {"source": hit["source"], "applied": hit.get("applied") or []}


# ---------------------------------------------------------------- proactive insights for the chat


@router.get("/ecl-dashboard/proactive")
async def proactive(lang: str = "en", request: Request = None) -> list:
    """The stored tile analyses for the whole portfolio (QTD), most severe first, in the reader's language
    and, when the reader has their own AI Insights skill, written with it."""
    uid = request.headers.get("x-auto-ontology-user-id") if request else None
    from auto_ontology.server import tenancy  # noqa: PLC0415
    from auto_ontology.server.packs import home  # noqa: PLC0415

    tenant = await run_in_threadpool(tenancy.require, request)
    if tenant.dashboard_kind != "ecl":  # any other organisation: the largest movements on its own dashboards
        return await run_in_threadpool(home.cards, tenant)

    def build():
        p = data.params("all", "all", "qtd", None)
        h = personal.skill_hash(uid, "insights")
        lg = "ar" if lang == "ar" else "en"
        out = []
        for tile in ("overview", "stages", "migrations", "countries", "sectors", "products", "exposures"):
            keys = [insights.insight_key(tile, lg, h), insights.insight_key(tile, lg), insights.insight_key(tile)]
            row = next((r for r in (store.latest(p, k) for k in dict.fromkeys(keys)) if r), None)
            if not row:
                continue
            pl = row["payload"]
            sev = [f.get("severity") for f in pl.get("findings", [])]
            rank = 0 if "high" in sev else 1 if "medium" in sev else 2
            out.append({"tile": tile, "tile_name": pl.get("tile_name"), "headline": pl.get("headline", {}).get("text"),
                        "severity": ["high", "medium", "low"][rank], "generated_at": pl.get("generated_at"), "rank": rank})
        if not out:
            pl = insights.get(p, "overview", lang=lg, user_id=uid)
            out.append({"tile": "overview", "tile_name": pl.get("tile_name"), "headline": pl["headline"]["text"],
                        "severity": "high", "generated_at": pl.get("generated_at"), "rank": 0})
        out.sort(key=lambda r: r["rank"])
        return out[:3]

    return insights.jsonable(await run_in_threadpool(build))


# ---------------------------------------------------------------- models offered in the chat box


@router.get("/ecl-dashboard/chat-models")
async def chat_models() -> dict:
    """Claude models (Claude CLI) and GPT models (Codex CLI) with their reasoning levels, from the proxy."""
    import httpx  # noqa: PLC0415

    base = os.environ.get("DECK_RUNNER_URL", "http://host.docker.internal:8787")
    try:
        async with httpx.AsyncClient(base_url=base, headers=_proxy_auth(), timeout=40) as http:
            return (await http.get("/v1/pick-models")).json()
    except Exception:  # noqa: BLE001 — the chat box then offers the Claude models it knows
        return {"models": [], "error": "The model list is not reachable"}


# ---------------------------------------------------------------- speech to text (Whisper on the host)


class AudioIn(BaseModel):
    audio: str  # base64 of the recorded question (webm/opus, mp4 or wav)
    lang: Literal["en", "ar"] = "en"


def _proxy_auth() -> dict[str, str]:
    """The model proxy's bearer token (LLM_PROXY_TOKEN); the proxy refuses calls without it."""
    tok = os.environ.get("LLM_PROXY_TOKEN", "")
    return {"Authorization": f"Bearer {tok}"} if tok else {}


@router.post("/ecl-dashboard/transcribe")
async def transcribe(body: AudioIn) -> dict:
    """A recorded question as text, by Whisper on the host (the proxy), for browsers whose own recognition fails."""
    import httpx  # noqa: PLC0415

    if len(body.audio) > 20_000_000:
        raise HTTPException(413, "The recording is too long")
    base = os.environ.get("DECK_RUNNER_URL", "http://host.docker.internal:8787")
    try:
        async with httpx.AsyncClient(base_url=base, headers=_proxy_auth(), timeout=120) as http:
            r = await http.post("/v1/transcribe", json={"audio": body.audio, "lang": body.lang})
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(503, "Speech recognition on the host is not reachable") from exc
    if r.status_code != 200:
        raise HTTPException(r.status_code, r.json().get("detail", "The recording could not be read"))
    return r.json()
