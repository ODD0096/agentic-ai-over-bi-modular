"""The context of a work item, assembled on the server for the person asking (spec §9.3, §9.6).

:func:`assemble` follows the retrieval sequence of §9.6: the person and organisation are resolved; the item is read
only if they may see it; the process, step and pinned template version are resolved; the people and their
responsibilities, the decisions before, what happens next per route, the current evidence summary, the linked
documents (ACL-checked now) and the freshness of the sources are added. The browser never builds this object: the
task-scoped Chief of Staff (:func:`chat`) sends only the item id and the message, and the server builds its context.

A hash of the bundle's source references is recorded (``work_context_snapshot``) so a later question can say whether
the context changed; the snapshot holds references and hashes, never document text.
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import HTTPException

from auto_ontology.server import ai_budget, grounding, tenancy

from . import decisions, documents, evidence, items, permissions, prework, store

CITE = re.compile(r"\[E(\d+)\]")


def assemble(tenant_id: str, user_id: str, item_id: str) -> dict[str, Any]:
    it = items.get(tenant_id, user_id, item_id)
    perms = permissions.permissions_of(tenant_id, user_id)
    roles = permissions.roles_of(tenant_id, user_id)
    names = items.people(tenant_id)
    if items.is_legacy(it):
        return {"subject": items.present(it, user_id, perms, roles, names), "legacy": it.get("legacy"),
                "why_me": "You made or are assigned this legacy task.", "process": None, "next": [],
                "people": [], "prior_decisions": [], "evidence_summary": None, "documents": [], "freshness": None}
    tenant = tenancy._load(tenant_id)
    step = decisions.step_view(tenant_id, user_id, it)
    assignments = store.q("SELECT actor_type, actor_id, responsibility, assigned_by, assigned_at, revoked_at, delegation_reason "
                          "FROM work_assignment WHERE tenant_id=%s AND work_item_id=%s ORDER BY id", (tenant_id, item_id))
    for a in assignments:
        a["name"] = (names.get(a["actor_id"]) or {}).get("name") or a["actor_id"]
    proc = None
    prior = []
    if it.get("process_id"):
        proc = store.q("SELECT p.*, v.version, v.hash, v.definition->>'title' AS template_title, t.code AS template_code "
                       "FROM process_instance p "
                       "JOIN process_template_version v ON v.tenant_id=p.tenant_id AND v.id=p.template_version_id "
                       "LEFT JOIN process_template t ON t.tenant_id=v.tenant_id AND t.id=v.template_id "
                       "WHERE p.tenant_id=%s AND p.id=%s", (tenant_id, it["process_id"]), one=True)
        prior = store.q("SELECT id, work_item_id, route_key, actor_id, rationale, decided_at FROM decision_record "
                        "WHERE tenant_id=%s AND process_id=%s ORDER BY decided_at", (tenant_id, it["process_id"]))
        for d in prior:
            d["actor"] = (names.get(d["actor_id"]) or {}).get("name") or d["actor_id"]
    pkg = prework.current_package(tenant_id, item_id)
    claims = store.q("SELECT verification_state, count(*) AS n FROM evidence_claim WHERE tenant_id=%s AND package_id=%s "
                     "GROUP BY 1", (tenant_id, pkg["id"])) if pkg else []
    refs = evidence.current_refs(tenant_id, it)
    docs = documents.related(tenant_id, user_id, it)
    fresh = prework.freshness(tenant_id, user_id, pkg) if pkg else None
    why = _why_me(it, user_id, roles, assignments)
    bundle = {
        "subject": items.present(it, user_id, perms, roles, names),
        "organisation": tenant.display_name if tenant else tenant_id,
        "module": it.get("module_id"),
        "business_scope": {**(proc or {}).get("setup", {}), **(it.get("impact") or {})} if proc else (it.get("impact") or {}),
        "process": {"id": proc["id"], "title": proc["title"], "status": proc["status"], "template": proc["template_title"],
                    # the template's code, so a step screen can show its module's own view (WS4: the variance worklist)
                    "code": proc.get("template_code"),
                    "version": proc["version"], "hash": proc["hash"], "started_by": names.get(proc["started_by"]) or
                    {"id": proc["started_by"]}, "started_at": proc["started_at"]} if proc else None,
        "step": step,
        "why_me": why,
        "next": [{"route": r["key"], "title": r["title"], "then": r["next_title"]} for r in (step or {}).get("routes") or []]
        or ([{"route": None, "title": "Submit", "then": "the next step of the process"}] if step else []),
        "people": assignments,
        "prior_decisions": prior,
        "evidence_summary": {"package": pkg["id"] if pkg else None, "package_status": pkg["status"] if pkg else None,
                             "claims": {c["verification_state"]: c["n"] for c in claims}, "sources": len(refs),
                             "documents": len(docs), "documents_restricted": sum(1 for d in docs if d["state"] == "restricted"),
                             "documents_outdated": sum(1 for d in docs if d["state"] in ("outdated", "withdrawn"))},
        "documents": docs,
        "freshness": fresh,
        "permissions": sorted(perms),
    }
    h = store.sha256(sorted(f"{r['source_type']}|{r['source_id']}|{r['source_version']}|{r['content_hash']}" for r in refs))
    last = store.q("SELECT context_hash FROM work_context_snapshot WHERE tenant_id=%s AND work_item_id=%s ORDER BY id DESC "
                   "LIMIT 1", (tenant_id, item_id), one=True)
    if not last or last["context_hash"] != h:
        store.q("INSERT INTO work_context_snapshot (tenant_id, work_item_id, context_hash, source_refs) VALUES (%s,%s,%s,%s)",
                (tenant_id, item_id, h, store.j([r["id"] for r in refs])))
    bundle["snapshot"] = {"hash": h, "changed": bool(last and last["context_hash"] != h)}
    return bundle


def _why_me(it: dict[str, Any], user_id: str, roles: set[str], assignments: list[dict[str, Any]]) -> str:
    if it["human_owner_id"] == user_id:
        a = next((a for a in reversed(assignments) if a["actor_id"] == user_id and a["responsibility"] == "accountable"), None)
        if a and a["assigned_by"] == "system:runtime":
            role = permissions.ROLES.get(it.get("assignee_role") or "", {}).get("label")
            return f"The process gave you this step{f' as {role}' if role else ''}."
        if a and a["assigned_by"] != user_id:
            who = (items.people(it["tenant_id"]).get(a["assigned_by"]) or {}).get("name") or "A colleague"
            return f"{who} assigned it to you{': ' + a['delegation_reason'] if a.get('delegation_reason') else ''}."
        return "You own this item."
    if not it["human_owner_id"] and it.get("assignee_role") in roles:
        return f"It waits in the queue of your role {permissions.ROLES[it['assignee_role']]['label']}: claim it to own it."
    if it["created_by"] == user_id:
        return "You created it; someone else owns it."
    return "You take part in this work (a reviewer, a colleague in the process, or an administrator)."


# ---------------------------------------------------------------------------------------- the task Chief of Staff


def chat_history(tenant_id: str, user_id: str, item_id: str) -> list[dict[str, Any]]:
    """This person's own conversation about the item (task-scoped; nobody else's)."""
    items.get(tenant_id, user_id, item_id)
    return store.q("SELECT id, role, body, citations, ungrounded, created_at FROM work_chat_message WHERE tenant_id=%s "
                   "AND work_item_id=%s AND author_id=%s ORDER BY id", (tenant_id, item_id, user_id))


def chat(tenant_id: str, user_id: str, item_id: str, message: str) -> dict[str, Any]:
    """One turn of the task-scoped Chief of Staff. The context is built here from the item id; the answer may only use the
    evidence, citations are checked, and figures not in the cited evidence are reported, stored and shown (§9.3)."""
    permissions.need(tenant_id, user_id, "work:read")
    it = items.get(tenant_id, user_id, item_id)
    if items.is_legacy(it):
        raise HTTPException(409, "The Chief of Staff works on canonical work items; open the legacy task in Tasks.")
    message = (message or "").strip()
    if not 1 <= len(message) <= 2000:
        raise HTTPException(422, "A message of 1 to 2,000 characters.")
    ctx = assemble(tenant_id, user_id, item_id)
    pv = prework.package_view(tenant_id, user_id, item_id)
    refs = evidence.current_refs(tenant_id, it)[-60:]
    readable = []
    for r in refs:
        if r["authority"] == "untrusted":
            continue
        state = evidence.recheck(tenant_id, user_id, r)["state"]
        if state in ("RESTRICTED", "UNAVAILABLE"):
            continue
        readable.append({**r, "current_state": state})
    by_e = {f"E{i + 1}": r for i, r in enumerate(readable)}
    history = chat_history(tenant_id, user_id, item_id)[-8:]
    pkg = pv.get("package")
    user = (f"Work item: {it['title']}\nState: {items.STATE_LABEL[it['state']]}\n"
            + (f"Process: {ctx['process']['title']} · step {ctx['step']['title'] if ctx.get('step') else ''}\n" if ctx["process"] else "")
            + ("Routes: " + "; ".join(f"{r['title']} (then {r['then']})" for r in ctx["next"]) + "\n" if ctx["next"] else "")
            + (f"\nDecision package ({pkg['status']}): {pkg['summary']}\n" if pkg else "\nNo decision package yet.\n")
            + "".join(f"- Fact ({c['verification_state']}): {c['statement']}\n" for c in pv.get("claims") or [])
            + "".join(f"- Option {o['title']}: {o['recommendation']}\n" for o in pv.get("options") or [])
            + "\nEvidence:\n" + "\n".join(f"{k}: {r['statement']}{' (STALE)' if r['current_state'] == 'STALE' else ''}"
                                          for k, r in by_e.items())
            + "\n\nConversation so far:\n" + "\n".join(f"{m['role']}: {m['body']}" for m in history)
            + f"\n\nThe person asks: {message}")
    tenant = tenancy._load(tenant_id)
    module_id = it.get("module_id") or (ctx.get("step") or {}).get("process", {}).get("module_id")
    try:
        from modules._platform.providers import complete  # noqa: PLC0415

        with ai_budget.for_tenant(tenant_id, "chat", agent="evidence_assistant", subject=("work_item", item_id)):
            answer = complete(prework.module_agent(module_id), [
                {"role": "system", "content": prework.prompt("chat", module_id, tenant.display_name if tenant else "")},
                {"role": "user", "content": user}])
    except ai_budget.AIGateError as exc:
        raise ai_budget.http_error(exc) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(503, f"The Chief of Staff is not available right now: {str(exc)[:200]}") from exc
    answer = (answer or "").strip()
    cited = sorted({f"E{n}" for n in CITE.findall(answer)} & set(by_e))
    bad_cites = sorted({f"E{n}" for n in CITE.findall(answer)} - set(by_e))
    ev = grounding.Evidence("\n".join(by_e[e]["statement"] for e in cited))
    ungrounded = grounding.ungrounded(CITE.sub("", answer), ev) + [f"unknown citation {c}" for c in bad_cites]
    citations = [{"marker": e, "evidence_id": by_e[e]["id"], "source_type": by_e[e]["source_type"],
                  "locator": by_e[e]["locator"], "version": by_e[e]["source_version"]} for e in cited]
    with store.tx() as cur:
        cur.execute("INSERT INTO work_chat_message (tenant_id, work_item_id, author_id, role, body) VALUES (%s,%s,%s,'user',%s)",
                    (tenant_id, item_id, user_id, message))
        reply = store.row(cur.execute(
            """INSERT INTO work_chat_message (tenant_id, work_item_id, author_id, role, body, citations, ungrounded)
               VALUES (%s,%s,%s,'assistant',%s,%s,%s) RETURNING id, role, body, citations, ungrounded, created_at""",
            (tenant_id, item_id, user_id, answer, store.j(citations), store.j(ungrounded))).fetchone())
        store.event(cur, tenant_id, "sidekick_answered", actor_type="agent", actor_id="agent:work_sidekick",
                    on_behalf_of=user_id, correlation_id=items.correlation(), work_item_id=item_id,
                    process_id=it.get("process_id"),
                    payload={"citations": [c["evidence_id"] for c in citations], "ungrounded": len(ungrounded)})
    return reply
