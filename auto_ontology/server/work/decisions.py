"""A human decision, confirmed on the server, frozen with the evidence it relied on (spec §6.2, §9.9, §10.2, §11).

Selecting an option in the Cockpit changes nothing. Only :func:`decide` does, and only after it has checked, in this
order: the same request was not already recorded (idempotency key, AC-21); the person may see the item and holds
``work:decide`` (``process:approve`` for an approval); they own it, or hold its queue's role; segregation of duties
(the step's ``exclude``, AC-19); a rationale; the item's version (409, AC-20); that the evidence is still the version
the package read (409 stale, AC-38); the chosen option is a route of the step (a draft alternative is not); and every
gate of the step (422 with the failing checks, AC-11). Then, in one transaction: the immutable ``decision_record``,
the hashed ``decision_evidence_manifest`` (AC-40), the item completed, the audit events, and the process moved on by
the chosen route. If any of it fails, none of it happened.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException

from . import evidence, gate_review, gates, items, permissions, policies, prework, runtime, store, templates

POLICY_VERSION = "work-decide-1"
MIN_RATIONALE = 10


def _step_and_process(cur: Any, tenant_id: str, item: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    proc, defn = runtime._proc(cur, tenant_id, item["process_id"])
    st = store.row(cur.execute("SELECT * FROM process_step_instance WHERE tenant_id=%s AND id=%s FOR UPDATE",
                               (tenant_id, item["step_instance_id"])).fetchone())
    step = runtime._step_def(defn, st["step_key"])
    return proc, defn, st, step


def super_approver(tenant_id: str, user_id: str, module_id: str | None, step: dict[str, Any]) -> bool:
    """A module's business super-approver (the FP&A Head: ``fpa:gate:approve:any``) may decide any business gate of
    that module in their own organisation, whoever owns the item — but not a gate that needs an independent
    sign-off (an investment committee, a regulator), and never past segregation of duties (checked after this)."""
    perm = gate_review.ANY_GATE_PERMISSION.get(module_id or "")
    g = gate_review.gate_of(step)
    return bool(perm and g and not g.get("independent_signoff")
                and perm in permissions.permissions_of(tenant_id, user_id))


def _authorise(tenant_id: str, user_id: str, item: dict[str, Any], step: dict[str, Any],
               module_id: str | None = None) -> set[str]:
    if user_id.startswith(("agent:", "system:")):
        raise HTTPException(403, "An agent or system never confirms a human decision.")
    perms = permissions.permissions_of(tenant_id, user_id)
    if "work:decide" not in perms:
        raise HTTPException(403, "Confirming a decision needs a business role with decision authority (work:decide).")
    if step["type"] == "HUMAN_APPROVAL" and "process:approve" not in perms:
        raise HTTPException(403, "An approval needs process:approve.")
    if super_approver(tenant_id, user_id, module_id, step):
        return perms
    roles = permissions.roles_of(tenant_id, user_id)
    owner = item["human_owner_id"]
    if owner and owner != user_id:
        raise HTTPException(403, "Only the item's accountable owner confirms it (or reassign it first).")
    if not owner and item.get("assignee_role") not in roles:
        raise HTTPException(403, "Only someone holding this step's role confirms it.")
    return perms


def step_gates(tenant_id: str, proc: dict[str, Any], step: dict[str, Any]) -> list[Any]:
    """The step's own gates plus the organisation's evidence baseline for the module (a policy only adds)."""
    return list(step.get("gates") or []) + policies.evidence_gates(tenant_id, proc.get("module_id"))


def decide(tenant_id: str, user_id: str, item_id: str, *, option_id: str | None, option_key: str | None,
           rationale: str, expected_version: int, idempotency_key: str,
           package_id: str | None = None, expected_candidate_hash: str | None = None,
           acknowledgements: list[str] | None = None) -> dict[str, Any]:
    key = (idempotency_key or "").strip()
    if not 8 <= len(key) <= 120:
        raise HTTPException(422, "An idempotency key of 8 to 120 characters.")
    prior = store.q("SELECT * FROM decision_record WHERE tenant_id=%s AND idempotency_key=%s", (tenant_id, key), one=True)
    if prior:
        if prior["work_item_id"] != item_id or prior["actor_id"] != user_id:
            raise HTTPException(409, "This idempotency key was used for another decision.")
        return {"decision": prior, "replayed": True}
    it = items.get(tenant_id, user_id, item_id)
    if items.is_legacy(it):
        raise HTTPException(409, "A legacy item is decided in its own screen; that is not a finance decision gate.")
    if it["type"] not in ("decision", "approval") or not it.get("step_instance_id"):
        raise HTTPException(409, "Only a decision or approval step is confirmed here.")
    if it["state"] != "AWAITING_APPROVAL":
        raise HTTPException(409, f"This item is {items.STATE_LABEL.get(it['state'], it['state']).lower()}, not awaiting a decision.")
    rationale = (rationale or "").strip()
    if len(rationale) < MIN_RATIONALE:
        raise HTTPException(422, f"Write a rationale of at least {MIN_RATIONALE} characters: a decision needs its reason.")
    # the gates first, read-only, so a refusal is explained (and recorded) without a half-made decision
    with store.tx() as cur:
        proc, defn, st, step = _step_and_process(cur, tenant_id, it)
    _authorise(tenant_id, user_id, it, step, defn.get("module_id"))
    with store.tx() as cur:
        excluded = runtime._excluded(cur, tenant_id, proc, list((step.get("assignee") or {}).get("exclude") or []))
    if user_id in excluded:
        raise HTTPException(403, "Segregation of duties: you took an earlier part in this process that excludes you "
                                 "from this step.")
    pkg = prework.current_package(tenant_id, item_id)
    if package_id and (not pkg or pkg["id"] != package_id):
        raise HTTPException(409, {"code": "package_superseded",
                                  "message": "The decision package changed since you opened it: review the new one."})
    if pkg:
        fr = prework.freshness(tenant_id, user_id, pkg)
        if fr["stale"]:
            raise HTTPException(409, {"code": "stale_evidence", "message": "A source changed since the package was "
                                      "prepared: ask the agent to prepare again before deciding.", "stale": fr["stale"]})
        if fr["unavailable"]:
            raise HTTPException(503, {"code": "source_unavailable",
                                      "message": "A source of the evidence cannot be reached now: the decision waits."})
    route_keys = [r["key"] for r in step.get("routes") or []]
    option = None
    if option_id:
        option = store.q("SELECT * FROM decision_option WHERE tenant_id=%s AND id=%s", (tenant_id, option_id), one=True)
        if not option or not pkg or option["package_id"] != pkg["id"]:
            raise HTTPException(409, "That option is not part of the current decision package.")
        if option["status"] == "DRAFT" or not option["route_key"]:
            raise HTTPException(422, "A draft alternative is not executable: choose a route of the process.")
        route = option["route_key"]
    else:
        route = option_key or ""
    if route not in route_keys:
        raise HTTPException(422, f"'{route}' is not a route of this step ({', '.join(route_keys)}).")
    # the exact version: a person who names the candidate they reviewed decides on it or not at all (Step 06 §12.2)
    if expected_candidate_hash is not None and gate_review.gate_of(step):
        cand = gate_review.resolve_candidate(tenant_id, proc)
        if cand.get("hash") != expected_candidate_hash:
            raise HTTPException(409, {"code": "STALE_CANDIDATE", "message": "The version decided on changed since you "
                                      "opened it: review the new one.", "expected": expected_candidate_hash,
                                      "current": cand.get("hash")})
    gates.load_providers()  # a module registers its guards with its checks
    for guard in gate_review.DECISION_GUARDS.get(proc.get("module_id") or "", []):
        guard(tenant_id, user_id, proc, step, route,
              {"expected_candidate_hash": expected_candidate_hash, "acknowledgements": list(acknowledgements or [])})
    ctx = gates.Ctx(tenant_id, proc, it)
    all_gates = step_gates(tenant_id, proc, step)
    previews = [gates.preview(ctx, g) for g in all_gates]
    if any(not g["ok"] for g in previews):
        with store.tx() as cur:
            results = [gates.run(cur, ctx, g, "work_item", item_id) for g in all_gates]
            store.event(cur, tenant_id, "gate_blocked", actor_type="system", actor_id="system:gates",
                        correlation_id=items.correlation(), work_item_id=item_id, process_id=it["process_id"],
                        payload={"attempt_by": user_id, "route": route,
                                 "checks": [{k: r[k] for k in ("name", "ok", "code", "receipt_id")} for r in results]},
                        template_version_id=proc["template_version_id"])
        raise HTTPException(422, {"code": "gate_failed", "message": "A gate of this step does not pass.", "gates": results})
    cid = items.correlation()
    with store.tx() as cur:
        it2 = items._locked(cur, tenant_id, item_id, expected_version)
        if it2["state"] != "AWAITING_APPROVAL":
            raise HTTPException(409, "Someone decided on this item a moment ago.")
        proc, defn, st, step = _step_and_process(cur, tenant_id, it2)
        results = [gates.run(cur, ctx, g, "work_item", item_id) for g in step_gates(tenant_id, proc, step)]
        if any(not r["ok"] for r in results):
            raise HTTPException(422, {"code": "gate_failed", "message": "A gate stopped passing.", "gates": results})
        tv = store.row(cur.execute("SELECT id, hash, version FROM process_template_version WHERE tenant_id=%s AND id=%s",
                                   (tenant_id, proc["template_version_id"])).fetchone())
        roles = sorted(permissions.roles_of(tenant_id, user_id))
        rec = store.row(cur.execute(
            """INSERT INTO decision_record (tenant_id, work_item_id, decision_package_id, option_id, option_key, route_key,
                   actor_id, actor_roles, rationale, prior_state, outcome_state, item_version, process_id, step_instance_id,
                   template_version_id, source_hash, policy_version, idempotency_key)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'COMPLETED',%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (tenant_id, item_id, pkg["id"] if pkg else None, option["id"] if option else None,
             option["option_key"] if option else route, route, user_id, roles, rationale, it2["state"], it2["version"],
             proc["id"], st["id"], tv["id"], pkg["source_hash"] if pkg else None,
             f"{POLICY_VERSION}+{gates.RULE_VERSION}+template:{tv['hash'][:12]}", key)).fetchone())
        manifest = _manifest(cur, tenant_id, rec, it2, pkg, option, results, tv, step)
        if acknowledgements or expected_candidate_hash:  # what the person confirmed they saw (never a free claim)
            manifest["acknowledgements"] = sorted(set(acknowledgements or []))
            manifest["candidate_hash_confirmed"] = expected_candidate_hash
        mh = store.sha256(manifest)
        svh = store.sha256(sorted(f"{s['source_id']}|{s['source_version']}|{s['content_hash']}" for s in manifest["sources"]))
        cur.execute("""INSERT INTO decision_evidence_manifest (tenant_id, decision_record_id, manifest, manifest_hash,
                           source_versions_hash) VALUES (%s,%s,%s,%s,%s)""", (tenant_id, rec["id"], store.j(manifest), mh, svh))
        sets: dict[str, Any] = {"state": "COMPLETED", "completed_at": datetime.now(timezone.utc)}
        if not it2["human_owner_id"]:
            sets["human_owner_id"] = user_id
            cur.execute("INSERT INTO work_assignment (tenant_id, work_item_id, actor_type, actor_id, responsibility, "
                        "assigned_by) VALUES (%s,%s,'human',%s,'accountable',%s)", (tenant_id, item_id, user_id, user_id))
        items._bump(cur, tenant_id, item_id, sets)
        store.event(cur, tenant_id, "decision_confirmed", actor_type="human", actor_id=user_id, correlation_id=cid,
                    work_item_id=item_id, process_id=proc["id"], decision_id=rec["id"], before_state=it2["state"],
                    after_state="COMPLETED", reason=rationale,
                    payload={"route": route, "option": rec["option_id"], "roles": roles, "manifest_hash": mh,
                             "gates": [{k: r[k] for k in ("name", "ok", "receipt_id")} for r in results]},
                    source_versions={"package_hash": pkg["source_hash"] if pkg else None, "sources": svh},
                    template_version_id=tv["id"], policy_version=rec["policy_version"], idempotency_key=key)
        review = None
        if gate_review.needs_review(step, route):
            # a gate: the process waits for the final agent review of exactly this version (spec FP&A G)
            review = gate_review.request(cur, tenant_id, proc, st, step, rec, route, cid)
            nxt = None
        else:
            nxt = runtime.complete_route(cur, tenant_id, proc, defn, st, route,
                                         {"decision": rec["id"], "route": route, "by": user_id}, user_id, cid)
    runtime.wake()
    return {"decision": rec, "manifest_hash": mh, "next_step": nxt, "replayed": False,
            "review_request": review["id"] if review else None}


def _manifest(cur: Any, tenant_id: str, rec: dict[str, Any], item: dict[str, Any], pkg: dict[str, Any] | None,
              option: dict[str, Any] | None, gate_results: list[dict[str, Any]], tv: dict[str, Any],
              step: dict[str, Any]) -> dict[str, Any]:
    """What the decision relied on, by identity, version, locator and hash (never the content itself)."""
    claims, sources = [], []
    if pkg:
        for c in cur.execute("SELECT * FROM evidence_claim WHERE tenant_id=%s AND package_id=%s ORDER BY ordinal",
                             (tenant_id, pkg["id"])).fetchall():
            links = cur.execute("""SELECT l.relation, l.verification_state, e.id, e.source_type, e.source_system, e.source_id,
                                          e.source_version, e.locator, e.content_hash, e.as_of
                                     FROM evidence_claim_link l JOIN evidence_reference e ON e.tenant_id=l.tenant_id
                                      AND e.id=l.evidence_ref_id WHERE l.tenant_id=%s AND l.claim_id=%s""",
                                (tenant_id, c["id"])).fetchall()
            claims.append({"claim_id": c["id"], "statement": c["statement"], "state": c["verification_state"],
                           "evidence": [x["id"] for x in links]})
            for x in links:
                if not any(s["evidence_id"] == x["id"] for s in sources):
                    sources.append({"evidence_id": x["id"], "type": x["source_type"], "system": x["source_system"],
                                    "source_id": x["source_id"], "source_version": x["source_version"],
                                    "locator": x["locator"], "content_hash": x["content_hash"], "as_of": x["as_of"]})
    docs = cur.execute("""SELECT object_ref, object_version, relation_type FROM context_link WHERE tenant_id=%s
                           AND object_type='document' AND relevance='relevant' AND ((subject_type='work_item' AND subject_id=%s)
                           OR (subject_type='process' AND subject_id=%s))""",
                       (tenant_id, item["id"], item.get("process_id") or "")).fetchall()
    run = cur.execute("SELECT id, model, tool_policy_version FROM agent_work_run WHERE tenant_id=%s AND id=%s",
                      (tenant_id, (pkg or {}).get("created_by_run_id") or "")).fetchone()
    return {
        "decision_id": rec["id"], "work_item_id": item["id"], "process_id": rec["process_id"],
        "decided_by": rec["actor_id"], "roles": rec["actor_roles"], "route": rec["route_key"], "rationale": rec["rationale"],
        "decided_at": rec["decided_at"], "template": {"version_id": tv["id"], "version": tv["version"], "hash": tv["hash"],
                                                      "step": step["key"]},
        "policy_version": rec["policy_version"],
        "package": {"id": pkg["id"], "status": pkg["status"], "source_hash": pkg["source_hash"],
                    "model": pkg.get("model")} if pkg else None,
        "agent_run": {"id": run["id"], "model": run["model"], "tool_policy": run["tool_policy_version"]} if run else None,
        "option": {"id": option["id"], "title": option["title"], "origin": option["origin"], "status": option["status"],
                   "claims": option["claim_ids"]} if option else {"route_only": rec["route_key"]},
        "claims": claims, "sources": sources,
        "documents": [{"document_id": d["object_ref"], "version": d["object_version"], "relation": d["relation_type"]}
                      for d in docs],
        "gate_receipts": [{"check": r["name"], "ok": r["ok"], "code": r["code"], "receipt_id": r["receipt_id"]}
                          for r in gate_results],
    }


def escalate(tenant_id: str, user_id: str, item_id: str, to_user: str, reason: str) -> dict[str, Any]:
    """Bring a manager in, with a reason: they become a reviewer and are told; the accountable owner stays."""
    it = items.get(tenant_id, user_id, item_id)
    if items.is_legacy(it):
        raise HTTPException(409, "Escalate a legacy item in its own screen.")
    if len((reason or "").strip()) < 10:
        raise HTTPException(422, "Give a reason to escalate (at least 10 characters).")
    if "work:assign" not in permissions.permissions_of(tenant_id, to_user):
        raise HTTPException(422, "Escalate to someone with a managing role (work:assign).")
    if to_user == user_id:
        raise HTTPException(422, "Escalate to someone else.")
    with store.tx() as cur:
        cur.execute("INSERT INTO work_assignment (tenant_id, work_item_id, actor_type, actor_id, responsibility, assigned_by, "
                    "delegation_reason) VALUES (%s,%s,'human',%s,'reviewer',%s,%s)",
                    (tenant_id, item_id, to_user, user_id, reason.strip()[:300]))
        cur.execute("UPDATE work_item SET priority=1, updated_at=now() WHERE tenant_id=%s AND id=%s AND priority<>1",
                    (tenant_id, item_id))
        store.event(cur, tenant_id, "escalated", actor_type="human", actor_id=user_id, correlation_id=items.correlation(),
                    work_item_id=item_id, process_id=it.get("process_id"), reason=reason.strip(), payload={"to": to_user})
        items.notify(cur, tenant_id, to_user, item_id, "escalation", f"Escalated to you: {it['title']}",
                     f"escalated:{item_id}:{to_user}")
    return {"ok": True}


def get_decision(tenant_id: str, user_id: str, decision_id: str) -> dict[str, Any]:
    rec = store.q("SELECT * FROM decision_record WHERE tenant_id=%s AND id=%s", (tenant_id, decision_id), one=True)
    if not rec:
        raise HTTPException(404, "No such decision")
    items.get(tenant_id, user_id, rec["work_item_id"])  # 404 unless the item is visible
    return rec


def manifest_view(tenant_id: str, user_id: str, decision_id: str) -> dict[str, Any]:
    """The frozen manifest, with each source re-checked for this viewer: a source they may no longer read keeps its
    identity and hash but shows no content (§9.9: a manifest is no lasting right to re-read a source)."""
    rec = get_decision(tenant_id, user_id, decision_id)
    m = store.q("SELECT * FROM decision_evidence_manifest WHERE tenant_id=%s AND decision_record_id=%s",
                (tenant_id, decision_id), one=True)
    if not m:
        raise HTTPException(404, "No manifest")
    body = m["manifest"]
    recomputed = store.sha256(body)
    for s in body.get("sources") or []:
        ref = store.q("SELECT * FROM evidence_reference WHERE tenant_id=%s AND id=%s", (tenant_id, s["evidence_id"]), one=True)
        s["now"] = evidence.recheck(tenant_id, user_id, ref)["state"] if ref else "UNAVAILABLE"
        s["readable_now"] = s["now"] not in ("RESTRICTED", "UNAVAILABLE")
    return {"decision": rec, "manifest": body, "manifest_hash": m["manifest_hash"],
            "hash_matches": recomputed == m["manifest_hash"], "source_versions_hash": m["source_versions_hash"],
            "created_at": m["created_at"]}


def dossier(tenant_id: str, user_id: str, decision_id: str) -> dict[str, Any]:
    """The decision dossier for an authorised person (``audit:export`` or ``evidence:export``): the decision, its
    manifest (redacted to what they may read now), the item, the process and the whole chronology, with the ledger's
    hash chain verified. The export itself is logged (AC-42)."""
    perms = permissions.permissions_of(tenant_id, user_id)
    if not ({"audit:export", "evidence:export"} & perms):
        raise HTTPException(403, "Exporting a decision dossier needs audit:export or evidence:export.")
    mv = manifest_view(tenant_id, user_id, decision_id)
    rec = mv["decision"]
    item = store.q("SELECT * FROM work_item WHERE tenant_id=%s AND id=%s", (tenant_id, rec["work_item_id"]), one=True)
    events = store.q("SELECT id, event_type, actor_type, actor_id, on_behalf_of, before_state, after_state, reason, payload, "
                     "occurred_at, hash, prev_hash, template_version_id, policy_version FROM work_event WHERE tenant_id=%s AND "
                     "(work_item_id=%s OR (process_id IS NOT NULL AND process_id=%s)) ORDER BY id",
                     (tenant_id, rec["work_item_id"], rec["process_id"] or ""))
    redacted = [s["evidence_id"] for s in mv["manifest"].get("sources") or [] if not s["readable_now"]]
    chain = store.verify_chain(tenant_id)
    with store.tx() as cur:
        store.event(cur, tenant_id, "exported", actor_type="human", actor_id=user_id, correlation_id=items.correlation(),
                    work_item_id=rec["work_item_id"], process_id=rec["process_id"], decision_id=decision_id,
                    payload={"kind": "decision_dossier", "redacted_sources": redacted, "events": len(events)})
    return {"exported_by": user_id, "exported_at": datetime.now(timezone.utc).isoformat(), "decision": rec,
            "manifest": mv["manifest"], "manifest_hash": mv["manifest_hash"], "hash_matches": mv["hash_matches"],
            "redacted_sources": redacted,
            "item": {k: item[k] for k in ("id", "title", "type", "state", "human_owner_id", "process_id", "created_at",
                                           "completed_at")},
            "chronology": events, "ledger": chain,
            "note": "Source content is referenced by identity, version and hash; sources you may not read are redacted."}


def step_view(tenant_id: str, user_id: str, item: dict[str, Any]) -> dict[str, Any] | None:
    """The step behind an item: its routes, form, gates (previewed now) and SoD rule, for the Cockpit."""
    if not item.get("step_instance_id"):
        return None
    with store.tx() as cur:
        proc, defn, st, step = _step_and_process(cur, tenant_id, item)
    ctx = gates.Ctx(tenant_id, proc, item)
    by = {s["key"]: s for s in defn["steps"]}
    return {"step_id": st["id"], "key": step["key"], "type": step["type"], "title": step.get("title"),
            "iteration": st["iteration"], "status": st["status"], "form": step.get("form"),
            "routes": [{"key": r["key"], "title": r["title"], "next": r["next"],
                        "next_title": by[r["next"]].get("title") or templates.STEP_LABEL[by[r["next"]]["type"]]}
                       for r in step.get("routes") or []],
            "gates": [{**gates.preview(ctx, g), "policy": g.get("policy") if isinstance(g, dict) else None}
                      for g in step_gates(tenant_id, proc, step)] if item["state"] not in items.TERMINAL else [],
            "exclude": (step.get("assignee") or {}).get("exclude") or [],
            "role": (step.get("assignee") or {}).get("role"),
            "process": {"id": proc["id"], "title": proc["title"], "status": proc["status"],
                        "template": defn.get("title"), "template_version_id": proc["template_version_id"]}}
