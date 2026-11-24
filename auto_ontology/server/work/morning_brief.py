"""The Morning brief agent: a short, grounded brief for one person each morning (owner, 12 Nov 2026: "AI insights
becomes a Morning brief agent with a morning brief for the user; in personalisation the prompt can be edited with
version control; an admin can make a default version").

**The prompt** is versioned, append-only (``work_brief_prompt``; a trigger refuses UPDATE and DELETE). A person's
effective prompt is their own latest version, else the organisation's default (its latest version, set by an
administrator of that organisation), else the code default (``prompts/morning_brief.md``). Restoring an old version
writes a new version with the old body; "use the organisation default" writes a new personal version that follows the
default (``follows_default``), so the history is never rewritten.

**The brief** (``work_brief``) is written on refresh only: ``POST /api/me/morning-brief/refresh`` queues a row and a
``morning_brief`` outbox job; the Work runtime's worker runs it (:func:`run`). The run gathers the evidence the way the
work preparer does — the organisation's headline dashboard rows, approved forecasts, the person's open work and the
verified facts of the decisions waiting for them — asks the ``morning_brief`` agent through the platform's provider
call, and checks every sentence with the strict grounding check: a sentence whose figures are not in the evidence it
cites is dropped (and kept in ``dropped`` for the record), never shown as fact. Home never asks a model: ``GET
/api/me/morning-brief`` reads stored rows only. The background refresh queues one brief a morning for people who used
the brief in the last week (:func:`queue_mornings`).
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from auto_ontology.server import ai_budget, grounding, tenancy

from . import evidence, items, permissions, store

logger = logging.getLogger(__name__)
AGENT_ID = "morning_brief"
PROMPT_FILE = Path(__file__).parent / "prompts" / "morning_brief.md"
MIN_BODY, MAX_BODY = 20, 4000
MAX_NOTE = 200
# at most this many blocks per section (owner, 20 Nov 2026: "always in the system prompt, at most 3-4 points per
# category"): stated under every prompt, the organisation's and the person's too, and enforced on what is kept
MAX_PER_SECTION = 4
SECTION_RULE = (f"\n\nAlways: at most {MAX_PER_SECTION} blocks per section (three or four where the evidence holds that much), "
                "and exactly one block of kind \"top\".")
MORNING_HOUR = 6  # UTC: the background refresh queues a person's brief from this hour on
ACTIVE_DAYS = 7  # people who had a brief in this many days get one each morning


class BulletOut(BaseModel):
    """One block of the daily plan (owner, 18 Nov 2026: executive, short): a headline, one line on its face, and for
    the pop-up what the figures show and the suggested next steps (proposals: a person decides)."""

    text: str
    # the four sections of the brief (owner, 20 Nov 2026); the earlier kinds stay readable for stored briefs
    kind: Literal["top", "insight", "attention", "coming", "changed", "decide", "risk", "other"] = "attention"
    evidence: list[str] = Field(default_factory=list)
    title: str = ""
    why: list[str] = Field(default_factory=list)
    next: list[str] = Field(default_factory=list)
    # the top priority's status label ("Decision required") and who owns it (a role or person from the evidence)
    status: str = ""
    owner: str = ""


class BriefOut(BaseModel):
    summary: str
    bullets: list[BulletOut] = Field(default_factory=list)


# ----------------------------------------------------------------------------------------------- the prompt


def code_default() -> str:
    return PROMPT_FILE.read_text().strip()


def _member(tenant_id: str, user_id: str) -> None:
    if "work:read" not in permissions.permissions_of(tenant_id, user_id):
        raise HTTPException(403, "You are not a member of this organisation.")


def _need_admin(tenant_id: str, user_id: str) -> None:
    if not tenancy.is_org_admin(user_id, tenant_id):
        raise HTTPException(403, "Only an administrator of your organisation sets the Morning brief default.")


def _body(text: str | None) -> str:
    t = (text or "").strip()
    if not MIN_BODY <= len(t) <= MAX_BODY:
        raise HTTPException(422, f"The prompt must be {MIN_BODY} to {MAX_BODY} characters.")
    return t


def _versions(tenant_id: str, scope: str, user_id: str | None) -> list[dict[str, Any]]:
    rows = store.q("SELECT * FROM work_brief_prompt WHERE tenant_id=%s AND scope=%s AND user_id IS NOT DISTINCT FROM %s "
                   "ORDER BY version DESC", (tenant_id, scope, user_id))
    names = items.people(tenant_id)
    for r in rows:
        r["created_by_name"] = items.actor_name(r["created_by"], names)
    return rows


def _latest(tenant_id: str, scope: str, user_id: str | None) -> dict[str, Any] | None:
    return store.q("SELECT * FROM work_brief_prompt WHERE tenant_id=%s AND scope=%s AND user_id IS NOT DISTINCT FROM %s "
                   "ORDER BY version DESC LIMIT 1", (tenant_id, scope, user_id), one=True)


def org_effective(tenant_id: str) -> dict[str, Any]:
    """The organisation's default: its latest version (unless that version follows the code default), else code."""
    org = _latest(tenant_id, "org", None)
    if org and not org["follows_default"]:
        return {"body": org["body"], "source": "org", "version": org["version"], "id": org["id"]}
    return {"body": code_default(), "source": "code", "version": None, "id": None}


def effective(tenant_id: str, user_id: str) -> dict[str, Any]:
    """The prompt the agent uses for this person: their own latest version > the organisation default > the code."""
    mine = _latest(tenant_id, "user", user_id)
    if mine and not mine["follows_default"]:
        return {"body": mine["body"], "source": "user", "version": mine["version"], "id": mine["id"]}
    return org_effective(tenant_id)


def _append(tenant_id: str, scope: str, user_id: str | None, actor: str, body: str, note: str, *,
            follows_default: bool = False, restored_from: int | None = None) -> dict[str, Any]:
    with store.tx() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext('work_brief_prompt:' || %s || ':' || %s))",
                    (tenant_id, user_id or ""))
        n = cur.execute("SELECT coalesce(max(version), 0) + 1 AS n FROM work_brief_prompt WHERE tenant_id=%s AND scope=%s "
                        "AND user_id IS NOT DISTINCT FROM %s", (tenant_id, scope, user_id)).fetchone()["n"]
        row = store.row(cur.execute(
            """INSERT INTO work_brief_prompt (tenant_id, scope, user_id, version, body, note, follows_default, restored_from,
                   created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (tenant_id, scope, user_id, n, body, (note or "").strip()[:MAX_NOTE], follows_default, restored_from,
             actor)).fetchone())
        store.event(cur, tenant_id, "brief_prompt_versioned", actor_type="human", actor_id=actor,
                    correlation_id=items.correlation(),
                    payload={"scope": scope, "version": n, "follows_default": follows_default,
                             "restored_from": restored_from, "chars": len(body)})
    return row


def my_view(tenant_id: str, user_id: str) -> dict[str, Any]:
    _member(tenant_id, user_id)
    eff = effective(tenant_id, user_id)
    return {"effective": eff, "mine": _versions(tenant_id, "user", user_id),
            "org": _versions(tenant_id, "org", None), "org_effective": org_effective(tenant_id),
            "code_default": code_default(), "limits": {"min": MIN_BODY, "max": MAX_BODY, "note": MAX_NOTE},
            "can_admin": bool(tenancy.is_org_admin(user_id, tenant_id))}


def save_mine(tenant_id: str, user_id: str, body: str, note: str) -> dict[str, Any]:
    _member(tenant_id, user_id)
    _append(tenant_id, "user", user_id, user_id, _body(body), note)
    return my_view(tenant_id, user_id)


def _old(tenant_id: str, scope: str, user_id: str | None, version: int) -> dict[str, Any]:
    r = store.q("SELECT * FROM work_brief_prompt WHERE tenant_id=%s AND scope=%s AND user_id IS NOT DISTINCT FROM %s "
                "AND version=%s", (tenant_id, scope, user_id, version), one=True)
    if not r:
        raise HTTPException(404, "No such version.")
    return r


def restore_mine(tenant_id: str, user_id: str, version: int) -> dict[str, Any]:
    _member(tenant_id, user_id)
    old = _old(tenant_id, "user", user_id, version)
    _append(tenant_id, "user", user_id, user_id, old["body"], f"Restored version {version}",
            follows_default=old["follows_default"], restored_from=version)
    return my_view(tenant_id, user_id)


def reset_mine(tenant_id: str, user_id: str) -> dict[str, Any]:
    """Back to the organisation's default: a new personal version that follows it (history kept)."""
    _member(tenant_id, user_id)
    _append(tenant_id, "user", user_id, user_id, org_effective(tenant_id)["body"], "Uses the organisation default",
            follows_default=True)
    return my_view(tenant_id, user_id)


def org_view(tenant_id: str, user_id: str) -> dict[str, Any]:
    _need_admin(tenant_id, user_id)
    return {"effective": org_effective(tenant_id), "versions": _versions(tenant_id, "org", None),
            "code_default": code_default(), "limits": {"min": MIN_BODY, "max": MAX_BODY, "note": MAX_NOTE},
            "followers": store.q(
                """SELECT count(*) AS n FROM (SELECT DISTINCT ON (user_id) follows_default FROM work_brief_prompt
                    WHERE tenant_id=%s AND scope='user' ORDER BY user_id, version DESC) x WHERE NOT follows_default""",
                (tenant_id,), one=True)["n"]}


def _audit(tenant_id: str, user_id: str, action: str, detail: dict[str, Any], reason: str) -> None:
    from auto_ontology.server.packs import admin  # noqa: PLC0415

    admin._ensure()
    with admin._conn() as c:
        admin._audit(c, tenant_id, user_id, action, "morning_brief_prompt", detail, reason)


def save_org(tenant_id: str, user_id: str, body: str, note: str) -> dict[str, Any]:
    """An organisation administrator writes a new default version; the note is its reason, audited."""
    _need_admin(tenant_id, user_id)
    from auto_ontology.server.packs import admin  # noqa: PLC0415

    why = admin._reason(note)
    before = org_effective(tenant_id)
    row = _append(tenant_id, "org", None, user_id, _body(body), why)
    _audit(tenant_id, user_id, "brief_prompt_default_changed",
           {"before_version": before["version"], "before_source": before["source"], "version": row["version"]}, why)
    return org_view(tenant_id, user_id)


def restore_org(tenant_id: str, user_id: str, version: int) -> dict[str, Any]:
    _need_admin(tenant_id, user_id)
    old = _old(tenant_id, "org", None, version)
    why = f"Restored version {version}"
    row = _append(tenant_id, "org", None, user_id, old["body"], why, follows_default=old["follows_default"],
                  restored_from=version)
    _audit(tenant_id, user_id, "brief_prompt_default_changed", {"version": row["version"], "restored_from": version}, why)
    return org_view(tenant_id, user_id)


def reset_org(tenant_id: str, user_id: str) -> dict[str, Any]:
    """Back to the platform's prompt: a new organisation version that follows the code default."""
    _need_admin(tenant_id, user_id)
    why = "Uses the platform default"
    row = _append(tenant_id, "org", None, user_id, code_default(), why, follows_default=True)
    _audit(tenant_id, user_id, "brief_prompt_default_changed", {"version": row["version"], "follows_default": True}, why)
    return org_view(tenant_id, user_id)


# ----------------------------------------------------------------------------------------------- the brief


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _day(v: Any) -> str:
    if not v:
        return ""
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00")).date() if not isinstance(v, date) else v
    except ValueError:
        return str(v)[:10]
    return f"{d.day} {d.strftime('%b %Y')}"


def view(tenant_id: str, user_id: str) -> dict[str, Any]:
    """Today's brief for this person, from stored rows only (Home never asks a model)."""
    _member(tenant_id, user_id)
    rows = store.q("SELECT * FROM work_brief WHERE tenant_id=%s AND user_id=%s AND brief_date=%s "
                   "ORDER BY created_at DESC, id DESC LIMIT 5", (tenant_id, user_id, _today()))
    ready = next((r for r in rows if r["status"] == "READY"), None)
    pending = next((r for r in rows if r["status"] in ("QUEUED", "RUNNING")), None)
    failed = rows[0] if rows and rows[0]["status"] == "FAILED" else None
    return {"brief": _present(ready) if ready else None, "pending": bool(pending),
            "failed": {"error": failed["error"], "at": failed["generated_at"]} if failed else None,
            "agent": {"id": AGENT_ID, "name": "Morning brief agent"},
            "prompt": {k: v for k, v in effective(tenant_id, user_id).items() if k != "body"}}


def _present(r: dict[str, Any]) -> dict[str, Any]:
    return {k: r[k] for k in ("id", "brief_date", "summary", "bullets", "evidence", "generated_at", "prompt_scope",
                              "prompt_version", "data_as_of", "model")} | {"dropped": len(r["dropped"] or []),
                                                                           "hidden": list(r.get("hidden") or [])}


def hide(tenant_id: str, user_id: str, brief_id: str, index: int, hidden: bool) -> dict[str, Any]:
    """Take a block of the person's own brief off their Home, or put it back. Only the person's own brief; the brief's
    text and evidence are never changed."""
    _member(tenant_id, user_id)
    with store.tx() as cur:
        r = cur.execute("SELECT bullets, hidden FROM work_brief WHERE tenant_id=%s AND user_id=%s AND id=%s FOR UPDATE",
                        (tenant_id, user_id, brief_id)).fetchone()
        if not r:
            raise HTTPException(404, "No such brief of yours.")
        if not 0 <= index < len(r["bullets"] or []):
            raise HTTPException(422, "No such block in this brief.")
        now = set(r["hidden"] or [])
        now = now | {index} if hidden else now - {index}
        cur.execute("UPDATE work_brief SET hidden=%s WHERE tenant_id=%s AND id=%s",
                    (store.j(sorted(now)), tenant_id, brief_id))
    return view(tenant_id, user_id)


def refresh(tenant_id: str, user_id: str, *, trigger: str = "requested", requested_by: str | None = None) -> dict[str, Any]:
    """Queue a new brief for today (the worker writes it); a brief already queued or running is not queued twice."""
    _member(tenant_id, user_id)
    with store.tx() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext('work_brief:' || %s || ':' || %s))", (tenant_id, user_id))
        busy = cur.execute("SELECT id FROM work_brief WHERE tenant_id=%s AND user_id=%s AND status IN ('QUEUED','RUNNING') "
                           "AND created_at > now() - interval '15 minutes'", (tenant_id, user_id)).fetchone()
        if not busy:
            b = store.row(cur.execute("INSERT INTO work_brief (tenant_id, user_id, brief_date, trigger, requested_by) "
                                      "VALUES (%s,%s,%s,%s,%s) RETURNING *",
                                      (tenant_id, user_id, _today(), trigger, requested_by or user_id)).fetchone())
            cur.execute("INSERT INTO work_outbox (tenant_id, event_type, payload, idempotency_key) "
                        "VALUES (%s,'morning_brief',%s,%s)", (tenant_id, store.j({"brief_id": b["id"]}), f"brief:{b['id']}"))
    from . import runtime  # noqa: PLC0415

    runtime.wake()
    return view(tenant_id, user_id)


def gather(tenant_id: str, user_id: str) -> list[dict[str, Any]]:
    """The evidence of a brief: governed rows only, each with its source (no model writes SQL)."""
    refs: list[dict[str, Any]] = []
    for f in evidence.dashboard_facts(tenant_id, user_id, None)[:14]:
        refs.append({"statement": f["statement"], "source_type": f["source_type"], "source_id": f["source_id"],
                     "locator": f.get("locator"), "link": f.get("link"), "as_of": f.get("as_of")})
    for f in evidence.forecast_facts(tenant_id):
        refs.append({"statement": f["statement"], "source_type": f["source_type"], "source_id": f["source_id"],
                     "locator": f.get("locator"), "link": f.get("link"), "as_of": f.get("as_of")})
    try:
        mine = [x for x in items.list_items(tenant_id, user_id, scope="mine", include_done=False)
                if x["state"] not in items.TERMINAL][:8]
    except Exception as exc:  # noqa: BLE001 — a brief without the work list says so, it does not fail
        logger.info("Morning brief: open work unreadable for %s: %s", user_id, exc)
        mine = []
    for x in mine:
        due = f", due {_day(x['due_at'])}" if x.get("due_at") else ""
        why = f" ({'; '.join(x['rank_reasons'][:2])})" if x.get("rank_reasons") else ""
        refs.append({"statement": f"Open work item “{x['title']}”: {x.get('state_label') or x['state']}{due}{why}",
                     "source_type": "WORK_ITEM", "source_id": x["id"], "locator": f"work_item:{x['id']}",
                     "link": f"/home?cockpit={x['id']}", "as_of": None})
    try:
        from . import home  # noqa: PLC0415

        for i in home.insights(tenant_id, user_id, [x for x in mine if not x["source_system"].startswith("legacy_")], 3):
            for c in [c for c in i["claims"] if c["verification_state"] == "VERIFIED"][:3]:
                refs.append({"statement": f"For “{i['title']}”: {c['statement']}", "source_type": "VERIFIED_CLAIM",
                             "source_id": c["id"], "locator": f"evidence_claim:{c['id']}",
                             "link": f"/home?cockpit={i['item_id']}&tab=evidence", "as_of": None})
    except Exception as exc:  # noqa: BLE001
        logger.info("Morning brief: decision facts unreadable for %s: %s", user_id, exc)
    return refs


_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z“\"(])")


def _check(text: str, cited: list[dict[str, Any]], extra: str) -> list[str]:
    ev = grounding.Evidence("\n".join([extra, *(c["statement"] for c in cited)]))
    return grounding.ungrounded(text, ev)


def ground(out: BriefOut, refs: list[dict[str, Any]], today_line: str) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
    """Keep only what the evidence supports: summary sentences checked against all the evidence, bullets against the
    evidence they cite (a bullet must cite at least one item). What fails is returned as dropped, never shown."""
    by_e = {f"E{i + 1}": r for i, r in enumerate(refs)}
    dropped: list[dict[str, Any]] = []
    kept = []
    for s in _SENT.split((out.summary or "").strip()):
        if not s.strip():
            continue
        bad = _check(s, refs, today_line)
        if bad:
            dropped.append({"text": s[:400], "where": "summary", "why": f"Not in the evidence: {', '.join(bad)}"})
        else:
            kept.append(s.strip())
    bullets = []
    per: dict[str, int] = {}
    for b in out.bullets[: MAX_PER_SECTION * 4]:
        per[b.kind] = per.get(b.kind, 0) + 1
        if per[b.kind] > (1 if b.kind == "top" else MAX_PER_SECTION):
            dropped.append({"text": b.text[:400], "where": "bullet", "why": "More blocks in its section than the brief keeps"})
            continue
        ids = [e for e in dict.fromkeys(b.evidence) if e in by_e]
        if not ids:
            dropped.append({"text": b.text[:400], "where": "bullet", "why": "No evidence cited"})
            continue
        cited = [by_e[e] for e in ids]
        bad = _check(f"{b.title}. {b.text}", cited, today_line)
        if bad:
            dropped.append({"text": b.text[:400], "where": "bullet", "why": f"Not in the cited evidence: {', '.join(bad)}"})
            continue
        # the pop-up's lines are checked one by one against the same evidence; a line that fails is left out
        lines: dict[str, list[str]] = {"why": [], "next": []}
        for part in ("why", "next"):
            for line in getattr(b, part)[:4]:
                if _check(line, cited, today_line):
                    dropped.append({"text": line[:300], "where": f"bullet {part}", "why": "Not in the cited evidence"})
                else:
                    lines[part].append(line.strip()[:300])
        bullets.append({"text": b.text[:400], "kind": b.kind, "evidence": ids, "title": b.title.strip()[:90],
                        "why": lines["why"], "next": lines["next"],
                        "status": b.status.strip()[:40] if not _check(b.status, cited, today_line) else "",
                        "owner": b.owner.strip()[:60] if not _check(b.owner, cited, today_line) else ""})
    return " ".join(kept)[:1200], bullets, dropped


def run(tenant_id: str, brief_id: str) -> None:
    """Write one queued brief (the Work runtime's worker calls this)."""
    b = store.q("UPDATE work_brief SET status='RUNNING', started_at=now() WHERE tenant_id=%s AND id=%s AND status='QUEUED' "
                "RETURNING *", (tenant_id, brief_id), one=True)
    if not b:
        return
    user_id = b["user_id"]
    prompt = effective(tenant_id, user_id)
    try:
        refs = gather(tenant_id, user_id)
        tenant = tenancy._load(tenant_id)
        names = items.people(tenant_id)
        person = (names.get(user_id) or {}).get("name") or "the person"
        today = _today()
        today_line = f"Today is {_day(today)} ({today.isoformat()})."
        as_of = max((str(r["as_of"]) for r in refs if r.get("as_of")), default=None)
        out: BriefOut | None = None
        if refs:
            system = (prompt["body"].replace("{organisation}", tenant.display_name if tenant else "the organisation")
                      .replace("{person}", person)) + SECTION_RULE
            user = (f"{today_line}\nThe brief is for {person}.\n\nEvidence:\n"
                    + "\n".join(f"E{i + 1}: {r['statement']}" for i, r in enumerate(refs)))
            from . import prework  # noqa: PLC0415 — the platform's one provider call path (and the tests' stand-in)

            agent = {"provider": "openai", "model": "sonnet-cli", "max_tokens": 1500}
            with ai_budget.for_tenant(tenant_id, "work", agent=AGENT_ID, subject=("morning_brief", brief_id)):
                out = prework._call(agent, system, user, BriefOut)
            if out is None:
                raise RuntimeError("The agent's answer could not be read.")
            summary, bullets, dropped = ground(out, refs, today_line)
            model = agent["model"]
        else:
            summary, bullets, dropped, model = ("No governed figure or open work could be read for you this morning: "
                                                "nothing to brief yet."), [], [], None
        used = sorted({e for x in bullets for e in x["evidence"]}, key=lambda e: int(e[1:]))
        ev = [{"id": e, **{k: refs[int(e[1:]) - 1].get(k) for k in ("statement", "source_type", "source_id", "locator",
                                                                       "link", "as_of")}} for e in used]
        with store.tx() as cur:
            cur.execute("""UPDATE work_brief SET status='READY', summary=%s, bullets=%s, evidence=%s, dropped=%s,
                               prompt_id=%s, prompt_scope=%s, prompt_version=%s, model=%s, data_as_of=%s, generated_at=now()
                            WHERE tenant_id=%s AND id=%s""",
                        (summary, store.j(bullets), store.j(ev), store.j(dropped), prompt["id"], prompt["source"],
                         prompt["version"], model, as_of, tenant_id, brief_id))
            store.event(cur, tenant_id, "morning_brief_written", actor_type="agent", actor_id=f"agent:{AGENT_ID}",
                        on_behalf_of=user_id, correlation_id=items.correlation(),
                        payload={"brief": brief_id, "evidence": len(refs), "bullets": len(bullets), "dropped": len(dropped),
                                 "prompt": {"scope": prompt["source"], "version": prompt["version"]}})
    except Exception as exc:  # noqa: BLE001 — the brief fails visibly; the earlier brief stays shown
        logger.warning("Morning brief %s failed: %s", brief_id, exc)
        store.q("UPDATE work_brief SET status='FAILED', error=%s, generated_at=now() WHERE tenant_id=%s AND id=%s",
                (str(exc)[:300], tenant_id, brief_id))


def queue_mornings(tenant_id: str) -> int:
    """Once a morning (from ``MORNING_HOUR`` UTC): queue today's brief for each member who had a brief in the last
    ``ACTIVE_DAYS`` days and has none today. Called by the background refresh loop; never asks a model itself."""
    if datetime.now(timezone.utc).hour < MORNING_HOUR:
        return 0
    people = store.q(
        """SELECT DISTINCT user_id FROM work_brief WHERE tenant_id=%s AND brief_date >= %s::date - %s
             AND user_id NOT IN (SELECT user_id FROM work_brief WHERE tenant_id=%s AND brief_date=%s)""",
        (tenant_id, _today(), ACTIVE_DAYS, tenant_id, _today()))
    members = tenancy.people_of(tenant_id)
    n = 0
    for p in people:
        if p["user_id"] not in members:
            continue
        try:
            refresh(tenant_id, p["user_id"], trigger="morning", requested_by="system:morning_brief")
            n += 1
        except Exception as exc:  # noqa: BLE001
            logger.info("Morning brief not queued for %s: %s", p["user_id"], exc)
    return n
