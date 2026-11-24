"""Related documents of a work item: references into the governed document index, never copies (spec §9.5, §9.8;
ADR-WORK-006).

Documents live in the harness index (schema ``harness_rag``: source, document with version and effective date,
document_acl, chunk). Work stores only a reference (connector, document id) and the exact version and content hash
seen, in ``document_reference`` / ``document_version_reference``, and a ``context_link`` saying how the document relates
to the item (required, supporting, prior submission, policy, contract, communication). Every read of a document's
content (a preview, the agent's retrieval, a manifest, a dossier export) goes through the harness's ACL check *at that
moment* (``search.fetch_chunk`` / the document ACL), so a revoked document stops showing at once (AC-37, AC-43).

Relevance is not trust (§9.8): a linked document is "relevant" until a claim of a decision package is verified
against one of its passages; an outdated or withdrawn version never satisfies a gate (AC-36).
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException

from auto_ontology.server import tenancy

from . import items, permissions, store

logger = logging.getLogger(__name__)
RELATIONS = ("required", "supporting", "prior_submission", "policy", "contract", "communication", "related")
RELATION_LABEL = {"required": "Required", "supporting": "Supporting", "prior_submission": "Prior submissions",
                  "policy": "Policies", "contract": "Contracts", "communication": "Communications", "related": "Related"}
CONNECTOR = "harness_rag"


def context(tenant_id: str, user_id: str):  # noqa: ANN201 — harness ServerContext
    from auto_ontology.harness.identity import context_for_user  # noqa: PLC0415

    return context_for_user(user_id, tenant_lookup=lambda _u: tenancy._load(tenant_id),
                            admin_check=lambda u: tenancy.is_org_admin(u, tenant_id))


def _readable(tenant_id: str, user_id: str, document_id: str) -> dict[str, Any] | None:
    """The document's current metadata, if this person may read it now (else None)."""
    from auto_ontology.harness.rag import store as rag  # noqa: PLC0415

    ctx = context(tenant_id, user_id)
    try:
        with rag.connect() as conn:
            r = conn.execute(_doc_sql(), {"tenant": tenant_id, "doc": document_id,
                                          "principals": list(ctx.principals())}).fetchone()
    except Exception as exc:  # noqa: BLE001 — the index is down: the source is unavailable, never readable
        logger.info("document index unavailable: %s", exc)
        raise HTTPException(503, {"code": "source_unavailable", "message": "The document index cannot be reached."}) from exc
    if not r:
        return None
    return {"document_id": r[0], "title": r[1], "filename": r[2], "version": r[3], "revision_label": r[4],
            "classification": r[5], "effective_date": r[6].isoformat() if r[6] else None, "status": r[7],
            "source_id": r[8], "source_name": r[9], "updated_at": r[10].isoformat() if r[10] else None}


def _doc_sql():  # noqa: ANN202
    from psycopg import sql  # noqa: PLC0415

    from auto_ontology.harness.rag import store as rag  # noqa: PLC0415

    return sql.SQL("""SELECT d.document_id, d.title, d.filename, d.version, d.revision_label, d.classification,
                             d.effective_date, d.status, d.source_id, s.name, d.updated_at
                        FROM {document} d JOIN {source} s ON s.tenant_id=d.tenant_id AND s.source_id=d.source_id
                       WHERE d.tenant_id=%(tenant)s AND d.document_id=%(doc)s AND s.status='active'
                         AND EXISTS (SELECT 1 FROM {acl} a WHERE a.tenant_id=d.tenant_id AND a.document_id=d.document_id
                                      AND a.principal = ANY(%(principals)s))""").format(
        document=rag.q("document"), source=rag.q("source"), acl=rag.q("document_acl"))


def version_state(tenant_id: str, document_id: str, version: str | None) -> str:
    """``current`` when ``version`` is still the document's active version; ``outdated`` when a newer one replaced it;
    ``withdrawn`` when the document is no longer active or gone. Not an access check (gates evaluate documents)."""
    from psycopg import sql  # noqa: PLC0415

    from auto_ontology.harness.rag import store as rag  # noqa: PLC0415

    try:
        with rag.connect() as conn:
            r = conn.execute(sql.SQL("SELECT version, status FROM {d} WHERE tenant_id=%s AND document_id=%s").format(
                d=rag.q("document")), (tenant_id, document_id)).fetchone()
    except Exception:  # noqa: BLE001
        return "unavailable"
    if not r or r[1] != "active":
        return "withdrawn"
    return "current" if (version is None or r[0] == version) else "outdated"


def search(tenant_id: str, user_id: str, query: str, k: int = 6) -> list[dict[str, Any]]:
    """Passages this person may read, for linking or for the agent working on their behalf."""
    from auto_ontology.harness.rag import search as rs  # noqa: PLC0415

    try:
        res = rs.search_documents(context(tenant_id, user_id), query, k=k)
    except Exception as exc:  # noqa: BLE001 — no index or no embedding service: no documents, said so
        logger.info("document search unavailable: %s", exc)
        return []
    return [{"chunk_id": h.chunk_id, "document_id": h.document_id, "title": h.title, "version": h.version,
             "anchor": h.anchor, "excerpt": h.text[:600], "score": h.score, "source": h.source_name,
             "effective_date": h.effective_date, "updated_at": h.updated_at, "content_hash": h.content_hash,
             "injection_suspect": h.injection_suspect} for h in res.hits]


def passage(tenant_id: str, user_id: str, chunk_id: str) -> dict[str, Any] | None:
    """One passage, if this person may read it now; None when absent or denied (indistinguishable)."""
    from auto_ontology.harness.rag import search as rs  # noqa: PLC0415

    try:
        h = rs.fetch_chunk(context(tenant_id, user_id), chunk_id)
    except Exception as exc:  # noqa: BLE001
        logger.info("passage unavailable: %s", exc)
        raise HTTPException(503, {"code": "source_unavailable", "message": "The document index cannot be reached."}) from exc
    if not h:
        return None
    return {"chunk_id": h.chunk_id, "document_id": h.document_id, "title": h.title, "version": h.version,
            "anchor": h.anchor, "text": h.text[:1500], "source": h.source_name, "effective_date": h.effective_date,
            "content_hash": h.content_hash, "injection_suspect": h.injection_suspect}


def _ref(cur: Any, tenant_id: str, doc: dict[str, Any], content_hash: str | None) -> str:
    r = cur.execute(
        """INSERT INTO document_reference (tenant_id, connector_id, repository, external_document_id, display_name,
               classification) VALUES (%s,%s,%s,%s,%s,%s)
           ON CONFLICT (tenant_id, connector_id, external_document_id) DO UPDATE SET display_name=EXCLUDED.display_name
           RETURNING id""",
        (tenant_id, CONNECTOR, doc["source_id"], doc["document_id"], doc["title"], doc["classification"])).fetchone()
    cur.execute("""INSERT INTO document_version_reference (tenant_id, document_id, external_version_id, content_hash,
                       effective_from, source_updated_at, status) VALUES (%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (tenant_id, document_id, external_version_id) DO NOTHING""",
                (tenant_id, r["id"], doc["version"] or "", content_hash or "", doc["effective_date"], doc["updated_at"],
                 doc["status"]))
    return r["id"]


def link(tenant_id: str, user_id: str, subject_type: str, subject_id: str, document_id: str, relation: str,
         note: str = "", content_hash: str | None = None) -> dict[str, Any]:
    """Link the document's current version to a work item or process, if the person may read it now."""
    permissions.need(tenant_id, user_id, "evidence:link")
    if relation not in RELATIONS:
        raise HTTPException(422, f"A relation is one of {', '.join(RELATIONS)}.")
    if subject_type == "work_item":
        it = items.get(tenant_id, user_id, subject_id)
        if items.is_legacy(it):
            raise HTTPException(409, "Documents are linked to canonical work items only.")
        process_id = it.get("process_id")
    elif subject_type == "process":
        from . import runtime  # noqa: PLC0415

        runtime.get_process(tenant_id, user_id, subject_id)
        process_id = subject_id
    else:
        raise HTTPException(422, "Link to a work item or a process.")
    doc = _readable(tenant_id, user_id, document_id)
    if not doc:
        raise HTTPException(404, "No such document, or you may not read it.")
    if doc["status"] != "active":
        raise HTTPException(409, "This document is not active (withdrawn or unreadable): it cannot be linked.")
    with store.tx() as cur:
        ref = _ref(cur, tenant_id, doc, content_hash)
        lk = store.row(cur.execute(
            """INSERT INTO context_link (tenant_id, subject_type, subject_id, object_type, object_ref, object_version,
                   relation_type, note, linked_by) VALUES (%s,%s,%s,'document',%s,%s,%s,%s,%s) RETURNING *""",
            (tenant_id, subject_type, subject_id, document_id, doc["version"], relation, (note or "")[:300],
             user_id)).fetchone())
        store.event(cur, tenant_id, "document_linked", actor_type="human", actor_id=user_id,
                    correlation_id=items.correlation(), work_item_id=subject_id if subject_type == "work_item" else None,
                    process_id=process_id, payload={"document": document_id, "version": doc["version"],
                                                    "relation": relation, "reference": ref, "link_id": lk["id"]},
                    source_versions={document_id: doc["version"]})
    return lk


def set_relevance(tenant_id: str, user_id: str, link_id: int, relevance: str, reason: str) -> dict[str, Any]:
    """Mark a link not relevant (or relevant again): an audited annotation, never a deletion (§9.5)."""
    permissions.need(tenant_id, user_id, "evidence:link")
    if relevance not in ("relevant", "not_relevant"):
        raise HTTPException(422, "relevant or not_relevant")
    if len((reason or "").strip()) < 5:
        raise HTTPException(422, "Give a reason (at least 5 characters).")
    lk = store.q("SELECT * FROM context_link WHERE tenant_id=%s AND id=%s", (tenant_id, link_id), one=True)
    if not lk:
        raise HTTPException(404, "No such link")
    if lk["subject_type"] == "work_item":
        items.get(tenant_id, user_id, lk["subject_id"])
    with store.tx() as cur:
        row = store.row(cur.execute("UPDATE context_link SET relevance=%s WHERE tenant_id=%s AND id=%s RETURNING *",
                                    (relevance, tenant_id, link_id)).fetchone())
        store.event(cur, tenant_id, "document_relevance_marked", actor_type="human", actor_id=user_id,
                    correlation_id=items.correlation(),
                    work_item_id=lk["subject_id"] if lk["subject_type"] == "work_item" else None,
                    reason=reason.strip(), payload={"link_id": link_id, "relevance": relevance, "document": lk["object_ref"]})
    return row


def related(tenant_id: str, user_id: str, item: dict[str, Any]) -> list[dict[str, Any]]:
    """The item's (and its process's) linked documents, each with its state for this viewer now: current,
    outdated or withdrawn, restricted when they may no longer read it, and whether it is verified evidence."""
    subjects = [("work_item", item["id"])]
    if item.get("process_id"):
        subjects.append(("process", item["process_id"]))
    links: list[dict[str, Any]] = []
    for st, sid in subjects:
        links += store.q("SELECT * FROM context_link WHERE tenant_id=%s AND subject_type=%s AND subject_id=%s "
                         "AND object_type='document' ORDER BY id", (tenant_id, st, sid))
    verified_docs = {r["source_id"] for r in store.q(
        """SELECT DISTINCT e.source_id FROM evidence_reference e JOIN evidence_claim_link l ON l.tenant_id=e.tenant_id
            AND l.evidence_ref_id=e.id WHERE e.tenant_id=%s AND e.source_type='DOCUMENT_PASSAGE'
            AND l.verification_state='VERIFIED' AND e.subject_id=%s""", (tenant_id, item["id"]))}
    out = []
    for lk in links:
        try:
            doc = _readable(tenant_id, user_id, lk["object_ref"])
        except HTTPException:
            doc, unavailable = None, True
        else:
            unavailable = False
        entry = {"link_id": lk["id"], "relation": lk["relation_type"], "group": RELATION_LABEL.get(lk["relation_type"]),
                 "relevance": lk["relevance"], "note": lk["note"], "linked_by": lk["linked_by"],
                 "linked_at": lk["valid_from"], "linked_version": lk["object_version"], "subject": lk["subject_type"],
                 "document_id": lk["object_ref"]}
        if unavailable:
            entry.update({"state": "unavailable", "title": None})
        elif not doc:
            entry.update({"state": "restricted", "title": None})  # existence is shown, nothing of its content
        else:
            state = version_state(tenant_id, lk["object_ref"], lk["object_version"])
            entry.update({"state": state, "title": doc["title"], "filename": doc["filename"],
                          "current_version": doc["version"], "effective_date": doc["effective_date"],
                          "source": doc["source_name"], "classification": doc["classification"],
                          "updated_at": doc["updated_at"],
                          "evidence": "verified" if lk["object_ref"] in verified_docs else "relevant_unverified"})
        out.append(entry)
    return out


def request(tenant_id: str, user_id: str, item_id: str, what: str, ask: str | None) -> dict[str, Any]:
    """Ask a colleague for a missing document or input: a new work item of type evidence_request, linked to the
    item (and its gate), assigned to ``ask`` (default: the item's owner)."""
    it = items.get(tenant_id, user_id, item_id)
    if items.is_legacy(it):
        raise HTTPException(409, "Request evidence on canonical work items only.")
    what = (what or "").strip()
    if len(what) < 5:
        raise HTTPException(422, "Say what is missing (at least 5 characters).")
    owner = ask or it["human_owner_id"] or user_id
    if not permissions.is_member(tenant_id, owner):
        raise HTTPException(422, "Ask a member of your organisation.")
    perms = permissions.permissions_of(tenant_id, user_id)
    if owner != user_id and "work:assign" not in perms and it["human_owner_id"] != user_id:
        raise HTTPException(403, "Only the item's owner or a manager asks a colleague for evidence.")
    cid = items.correlation()
    with store.tx() as cur:
        req = store.row(cur.execute(
            """INSERT INTO work_item (tenant_id, type, title, description, module_id, project_id, process_id, state,
                   priority, human_owner_id, created_by, source_system, source_id, labels)
               VALUES (%s,'evidence_request',%s,%s,%s,%s,%s,'READY',2,%s,%s,'frontier',%s,%s) RETURNING *""",
            (tenant_id, f"Evidence needed: {what[:120]}", f"For: {it['title']}\n\n{what}", it.get("module_id"),
             it.get("project_id"), it.get("process_id"), owner, user_id, f"evidence_request:{cid}",
             ["evidence"])).fetchone())
        cur.execute("INSERT INTO work_assignment (tenant_id, work_item_id, actor_type, actor_id, responsibility, assigned_by) "
                    "VALUES (%s,%s,'human',%s,'responsible',%s)", (tenant_id, req["id"], owner, user_id))
        cur.execute("""INSERT INTO context_link (tenant_id, subject_type, subject_id, object_type, object_ref, relation_type,
                           linked_by) VALUES (%s,'work_item',%s,'work_item',%s,'related',%s)""",
                    (tenant_id, req["id"], item_id, user_id))
        store.event(cur, tenant_id, "evidence_requested", actor_type="human", actor_id=user_id, correlation_id=cid,
                    work_item_id=item_id, process_id=it.get("process_id"), reason=what,
                    payload={"request_item": req["id"], "asked": owner})
        items.notify(cur, tenant_id, owner, req["id"], "evidence_request", f"Evidence requested: {what[:120]}",
                     f"evidence_request:{req['id']}")
    return req
