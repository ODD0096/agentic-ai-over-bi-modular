"""The tools a person can choose in the chat composer (ADR-20, product owner: "ik wil wel de tools kunnen selecteren
als eind gebruiker in de text balk").

Auto (no selection) is the normal routing. A selection limits the turn to those tools, enforced here on the server:
the chat route never runs a tool that is not selected. Choosing Data alone is the person's explicit mark that the
message is a question about the data (ADR-14: still only in their own chat turn). A tool the organisation switched off
in Admin → Tools cannot be chosen and is refused; the admin switch also applies in Auto.

The choice is kept per person (``chat_tool_choice``) so the composer shows it again next time.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
router = APIRouter()

# id, the capability whose Admin → Tools switch governs it, and plain words (en / nl)
TOOLS: list[dict[str, Any]] = [
    {
        "id": "data",
        "capability": "data.sql_read",
        "title": {"en": "Data", "nl": "Data"},
        "detail": {
            "en": "SQL engine: one read-only query on your organisation's data, for this message only.",
            "nl": "SQL-engine: één alleen-lezen query op de data van je organisatie, alleen voor dit bericht.",
        },
    },
    {
        "id": "documents",
        "capability": "knowledge.search",
        "title": {"en": "Documents", "nl": "Documenten"},
        "detail": {
            "en": "Quoted passages from your organisation's documents, with their sources.",
            "nl": "Geciteerde passages uit de documenten van je organisatie, met bronnen.",
        },
    },
    {
        "id": "definitions",
        "capability": "ontology.search",
        "title": {"en": "Definitions", "nl": "Definities"},
        "detail": {
            "en": "How your organisation defines a measure: the metric glossary and the dashboards' definitions.",
            "nl": "Hoe je organisatie een maatstaf definieert: de metriekenlijst en de definities in de dashboards.",
        },
    },
    {
        "id": "export",
        "capability": None,
        "title": {"en": "Export", "nl": "Exporteren"},
        "detail": {
            "en": "This conversation as a PDF, Word or PowerPoint file.",
            "nl": "Dit gesprek als PDF-, Word- of PowerPoint-bestand.",
        },
    },
]
IDS = [t["id"] for t in TOOLS]
CONTENT_TOOLS = ("data", "documents", "definitions")  # the ones that answer a question

DDL = """
CREATE TABLE IF NOT EXISTS chat_tool_choice (
    user_id text PRIMARY KEY,
    tools jsonb NOT NULL DEFAULT '[]'::jsonb,
    updated_at timestamptz NOT NULL DEFAULT now()
);
"""
_ready = False


def _q(sql: str, args: tuple = (), one: bool = False):  # noqa: ANN202
    global _ready
    from auto_ontology.server.ecl_dashboard import store  # noqa: PLC0415

    if not _ready:
        store._q(DDL)  # noqa: SLF001
        _ready = True
    return store._q(sql, args, one=one)  # noqa: SLF001


def _org_allows(tenant_id: str | None, capability: str | None) -> bool:
    if not capability or not tenant_id:
        return True
    from auto_ontology.harness.runtime import org_allows  # noqa: PLC0415

    try:
        return org_allows(tenant_id, capability)
    except Exception:  # noqa: BLE001 — unreadable: not offered (fail closed)
        logger.warning("Admin switch of %s unreadable", capability, exc_info=True)
        return False


def availability(user_id: str | None, lang: str = "en") -> list[dict[str, Any]]:
    """Every chat tool with whether this person may use it now, and why not."""
    from auto_ontology.harness import flags  # noqa: PLC0415
    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenant = tenancy.for_user(user_id) if user_id else None
    tid = getattr(tenant, "tenant_id", None)
    out = []
    for t in TOOLS:
        reason = ""
        if not _org_allows(tid, t["capability"]):
            reason = (
                "Switched off for your organisation (Admin → Tools)."
                if lang == "en"
                else "Uitgeschakeld voor je organisatie (Admin → Tools)."
            )
        elif t["id"] == "documents" and not flags.rag_enabled():
            reason = (
                "Document search is not switched on on this server."
                if lang == "en"
                else "Zoeken in documenten staat op deze server niet aan."
            )
        out.append(
            {
                "id": t["id"],
                "title": t["title"].get(lang, t["title"]["en"]),
                "detail": t["detail"].get(lang, t["detail"]["en"]),
                "available": not reason,
                "reason": reason,
            }
        )
    return out


def powerpoint_allowed(user_id: str | None) -> bool:
    """Admin → Tools: whether the organisation lets the PowerPoint deck tool make decks (a chat deck uses it)."""
    if not user_id:
        return True
    try:
        from auto_ontology.server import tenancy  # noqa: PLC0415
        from auto_ontology.server.packs import library  # noqa: PLC0415

        tenant = tenancy.for_user(user_id)
        if tenant is None:
            return True
        return bool(library.tool_setting(tenant.tenant_id, "powerpoint").get("enabled", True))
    except Exception:  # noqa: BLE001 — unreadable: no deck (fail closed)
        logger.warning("PowerPoint tool switch unreadable", exc_info=True)
        return False


def saved(user_id: str | None) -> list[str]:
    if not user_id:
        return []
    try:
        row = _q(
            "SELECT tools FROM chat_tool_choice WHERE user_id=%s", (user_id,), one=True
        )
    except Exception:  # noqa: BLE001
        logger.warning("chat tool choice unreadable", exc_info=True)
        return []
    tools = (row or {}).get("tools") or []
    return [t for t in tools if t in IDS]


def check(user_id: str | None, tools: list[str]) -> list[str]:
    """The selection, validated: unknown ids are a 422, a tool this person may not use now a 403 with the reason."""
    unknown = [t for t in tools if t not in IDS]
    if unknown:
        raise HTTPException(422, f"Unknown chat tool: {', '.join(unknown)}")
    avail = {a["id"]: a for a in availability(user_id)}
    for t in tools:
        if not avail[t]["available"]:
            raise HTTPException(403, f"{avail[t]['title']}: {avail[t]['reason']}")
    return [t for t in IDS if t in tools]  # canonical order, no duplicates


def label(tool_ids: list[str], lang: str) -> str:
    """'Tools used: Documents' (or that none was used) — the line every chat answer ends with."""
    titles = [
        t["title"].get(lang, t["title"]["en"]) for t in TOOLS if t["id"] in tool_ids
    ]
    if lang == "nl":
        return "Gebruikte tools: " + (
            ", ".join(titles)
            if titles
            else "geen (algemeen antwoord, zonder data of documenten)"
        )
    return "Tools used: " + (
        ", ".join(titles)
        if titles
        else "none (a general answer, without data or documents)"
    )


# --------------------------------------------------------------------------- routes


class ToolChoice(BaseModel):
    tools: list[str] = Field(default_factory=list, max_length=len(TOOLS))


def _user(request: Request) -> str:
    from auto_ontology.server.identity import resolve_internal_user  # noqa: PLC0415

    uid = resolve_internal_user(request, required=True)
    assert uid is not None
    return uid


@router.get("/chat/tools")
async def get_tools(request: Request, lang: str = "en") -> dict[str, Any]:
    """The tools this person can choose in the composer, with availability, and their saved choice ([] = Auto)."""
    uid = _user(request)
    lang = "nl" if lang == "nl" else "en"
    tools = await run_in_threadpool(availability, uid, lang)
    choice = await run_in_threadpool(saved, uid)
    usable = {t["id"] for t in tools if t["available"]}
    return {"tools": tools, "selected": [t for t in choice if t in usable]}


@router.put("/chat/tools")
async def put_tools(body: ToolChoice, request: Request) -> dict[str, Any]:
    """Save this person's choice; [] is Auto. A switched-off tool cannot be chosen (403)."""
    uid = _user(request)
    tools = await run_in_threadpool(check, uid, body.tools)
    await run_in_threadpool(
        _q,
        "INSERT INTO chat_tool_choice (user_id, tools) VALUES (%s, %s::jsonb) ON CONFLICT (user_id) DO UPDATE "
        "SET tools=EXCLUDED.tools, updated_at=now()",
        (uid, json.dumps(tools)),
    )
    return await get_tools(request)
