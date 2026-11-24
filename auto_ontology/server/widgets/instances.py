"""Saved widget instances: a person's permitted configuration of a definition (Step 02 §4.3, §6.3).

An instance holds only values the revision's ``filter_schema`` declares — no SQL, HTML, prompt or formula. It is
private to its owner; *share* is a separate, permission-checked operation that never widens access (the recipient
must be allowed to read the definition and the configured scope, and every result is computed in the recipient's
own scope). An instance is never implicitly published organisation-wide.

``source_policy``: ``latest_authorized`` follows the published revision (the live dashboard; the result shows the
revision it resolved); ``pin_versions`` keeps the exact revision saved (evidence for a decision or a closed project).
Writes carry an idempotency key (same key + same body → the same instance; same key + another body → 409) and
updates an expected version (a stale version → 409).
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException

from auto_ontology.server import tenancy
from auto_ontology.server.work import permissions

from . import access, execute, registry, store, validators
from .schemas import InstanceIn, InstancePatch, WidgetResult


def _scope_check(tenant_id: str, user_id: str, cfg: dict[str, Any]) -> bool:
    """Is the configured entity / business unit inside this person's FP&A scope? (Unknown ids are not.)"""
    ent, unit = cfg.get("entity", "all"), cfg.get("unit", "all")
    if ent in (None, "all") and unit in (None, "all"):
        return True
    from auto_ontology.server.fpa import data  # noqa: PLC0415
    from auto_ontology.server.fpa import scope as sc  # noqa: PLC0415

    s = sc.of(tenant_id, user_id)
    try:
        h = data.hierarchy(tenant_id)
    except data.NeedsSetup:
        return False
    if unit not in (None, "all") and (
        unit not in h["bus"] or not s.allows(bu_id=unit, h=h)
    ):
        return False
    return not (
        ent not in (None, "all")
        and (ent not in h["entities"] or not s.allows(entity_id=ent, h=h))
    )


def _public(r: dict[str, Any], uid: str) -> dict[str, Any]:
    return {
        k: r[k]
        for k in (
            "instance_id",
            "logical_id",
            "revision",
            "source_policy",
            "visibility",
            "title",
            "saved_config",
            "status",
            "version",
            "created_at",
            "updated_at",
            "legacy_ref",
        )
    } | {"mine": r["owner_user_id"] == uid}


def create(tenant_id: str, uid: str, body: InstanceIn) -> dict[str, Any]:
    st, rev = registry.readable(tenant_id, uid, body.logical_id, body.revision)
    if body.revision is not None and rev["status"] not in (
        "published",
        "superseded",
        "retired",
    ):
        raise HTTPException(409, "Only a revision that was published can be saved.")
    try:
        cfg = validators.check_config(rev["content"], dict(body.config))
    except validators.ConfigError as exc:
        raise HTTPException(422, str(exc)) from exc
    if not _scope_check(tenant_id, uid, cfg):
        raise HTTPException(
            403, "That entity or business unit is outside your FP&A data scope."
        )
    req = store.sha256(
        {
            "logical_id": body.logical_id,
            "revision": rev["revision"],
            "config": cfg,
            "title": body.title,
            "source_policy": body.source_policy,
        }
    )
    with store.tx() as cur:
        hit = cur.execute(
            "SELECT * FROM widget_instance WHERE tenant_id=%s AND owner_user_id=%s AND "
            "idempotency_key=%s",
            (tenant_id, uid, body.idempotency_key),
        ).fetchone()
        if hit:
            if hit["request_hash"] != req:
                raise HTTPException(
                    409, "This idempotency key was already used for a different widget."
                )
            return {**_public(store.row(hit), uid), "idempotent_replay": True}
        iid = str(uuid.uuid4())
        cur.execute(
            "INSERT INTO widget_instance (tenant_id, instance_id, logical_id, revision, source_policy, "
            "owner_user_id, visibility, title, saved_config, config_hash, idempotency_key, request_hash) "
            "VALUES (%s,%s,%s,%s,%s,%s,'private',%s,%s,%s,%s,%s) RETURNING *",
            (
                tenant_id,
                iid,
                body.logical_id,
                rev["revision"],
                body.source_policy,
                uid,
                (body.title or "").strip() or None,
                store.j(cfg),
                store.sha256(cfg),
                body.idempotency_key,
                req,
            ),
        )
        return _public(store.row(cur.fetchone()), uid)


def _visible_row(tenant_id: str, uid: str, iid: str) -> dict[str, Any]:
    r = store.q(
        "SELECT * FROM widget_instance WHERE tenant_id=%s AND instance_id=%s",
        (tenant_id, iid),
        one=True,
    )
    if r is None:
        # another organisation's id answers like an unknown one (WL-T06)
        raise HTTPException(404, "No such widget.")
    if r["owner_user_id"] != uid and r["visibility"] != "organization":
        shared = store.q(
            "SELECT 1 FROM widget_instance_share WHERE tenant_id=%s AND instance_id=%s AND "
            "recipient_user_id=%s",
            (tenant_id, iid, uid),
            one=True,
        )
        if not shared:
            raise HTTPException(404, "No such widget.")
    return r


def _revision_for(
    tenant_id: str, uid: str, r: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    """The revision an instance resolves to now, and what the reader should know about it."""
    st = registry.state(tenant_id, r["logical_id"])
    if st is None:
        raise HTTPException(404, "No such widget.")
    notes: list[str] = []
    rev = None
    if r["source_policy"] == "latest_authorized":
        rev = registry.published(st)
        if rev is None:
            notes.append(
                "This widget was retired: shown as it was last saved (no new placements)."
            )
    if rev is None:
        rev = registry.revision(st, r["revision"])
    if rev is None or not access.can_read(rev["content"], tenant_id, uid):
        raise HTTPException(404, "No such widget.")
    if rev["revision"] != r["revision"] and r["source_policy"] == "latest_authorized":
        notes.append(
            f"Saved on revision {r['revision']}; shown on the published revision {rev['revision']}."
        )
    return st, rev, notes


def get(tenant_id: str, uid: str, iid: str) -> dict[str, Any]:
    r = _visible_row(tenant_id, uid, iid)
    _, rev, notes = _revision_for(tenant_id, uid, r)
    return {
        **_public(r, uid),
        "resolved_revision": rev["revision"],
        "lifecycle": rev["status"],
        "notes": notes,
        "definition": registry._summary(
            registry.state(tenant_id, r["logical_id"]), rev
        ),
    }  # noqa: SLF001


def list_for(tenant_id: str, uid: str) -> dict[str, Any]:
    """Your saved widgets and those shared with you (a share whose definition you may no longer read is left out)."""
    rows = store.q(
        "SELECT i.* FROM widget_instance i WHERE i.tenant_id=%s AND (i.owner_user_id=%s OR EXISTS ("
        "SELECT 1 FROM widget_instance_share s WHERE s.tenant_id=i.tenant_id AND s.instance_id=i.instance_id "
        "AND s.recipient_user_id=%s)) ORDER BY i.created_at DESC",
        (tenant_id, uid, uid),
    )
    out = []
    for r in rows:
        try:
            _, rev, notes = _revision_for(tenant_id, uid, r)
        except HTTPException:
            continue
        out.append(
            {
                **_public(r, uid),
                "resolved_revision": rev["revision"],
                "lifecycle": rev["status"],
                "display_name": rev["content"]["display_name"],
                "notes": notes,
            }
        )
    return {"instances": out}


def patch(tenant_id: str, uid: str, iid: str, body: InstancePatch) -> dict[str, Any]:
    r = _visible_row(tenant_id, uid, iid)
    if r["owner_user_id"] != uid:
        raise HTTPException(403, "Only the person who saved this widget can change it.")
    cfg = r["saved_config"]
    if body.config is not None:
        st = registry.state(tenant_id, r["logical_id"])
        rev = registry.revision(st, r["revision"]) if st else None
        if rev is None:
            raise HTTPException(404, "No such widget.")
        try:
            cfg = validators.check_config(rev["content"], dict(body.config))
        except validators.ConfigError as exc:
            raise HTTPException(422, str(exc)) from exc
        if not _scope_check(tenant_id, uid, cfg):
            raise HTTPException(
                403, "That entity or business unit is outside your FP&A data scope."
            )
    with store.tx() as cur:
        n = cur.execute(
            "UPDATE widget_instance SET saved_config=%s, config_hash=%s, title=%s, source_policy=%s, "
            "version=version+1, updated_at=now() WHERE tenant_id=%s AND instance_id=%s AND version=%s",
            (
                store.j(cfg),
                store.sha256(cfg),
                r["title"]
                if body.title is None
                else ((body.title or "").strip() or None),
                body.source_policy or r["source_policy"],
                tenant_id,
                iid,
                body.expected_version,
            ),
        ).rowcount
        if n != 1:
            raise HTTPException(
                409, "This widget was changed meanwhile: reload it and try again."
            )
    return get(tenant_id, uid, iid)


def share(tenant_id: str, uid: str, iid: str, recipient: str) -> dict[str, Any]:
    """Share your saved widget with a colleague. Refused when they may not read the definition or the configured
    scope (WL-T05); a share never grants access to data: their result is computed in their own scope."""
    r = _visible_row(tenant_id, uid, iid)
    if r["owner_user_id"] != uid:
        raise HTTPException(403, "Only the person who saved this widget can share it.")
    if recipient == uid or not permissions.is_member(tenant_id, recipient):
        raise HTTPException(404, "No such person in your organisation.")
    st = registry.state(tenant_id, r["logical_id"])
    rev = registry.revision(st, r["revision"]) if st else None
    if (
        rev is None
        or not access.can_read(rev["content"], tenant_id, recipient)
        or not _scope_check(tenant_id, recipient, r["saved_config"])
        or not _has_fpa_scope(tenant_id, recipient, rev)
    ):
        tenancy.record_denial(
            uid, tenant_id, f"widget_share:{iid}->{recipient}", "widgets"
        )
        raise HTTPException(
            403,
            "That person is not authorised for this widget's data, so it cannot be shared "
            "with them.",
        )
    with store.tx() as cur:
        cur.execute(
            "INSERT INTO widget_instance_share (tenant_id, instance_id, recipient_user_id, granted_by) "
            "VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (tenant_id, iid, recipient, uid),
        )
        cur.execute(
            "UPDATE widget_instance SET visibility='shared', updated_at=now() WHERE tenant_id=%s AND "
            "instance_id=%s AND visibility='private'",
            (tenant_id, iid),
        )
        store.audit(
            cur,
            tenant_id,
            "instance_shared",
            actor_id=uid,
            logical_id=r["logical_id"],
            revision=r["revision"],
            object_ref=f"widget_instance:{iid}",
            payload={"recipient": recipient},
        )
    return get(tenant_id, uid, iid)


def _has_fpa_scope(tenant_id: str, user_id: str, rev: dict[str, Any]) -> bool:
    if "fpa:read" not in (
        (rev["content"].get("permission_policy") or {}).get("require") or []
    ):
        return True
    from auto_ontology.server.fpa import scope as sc  # noqa: PLC0415

    return not sc.of(tenant_id, user_id).empty


def result(tenant: tenancy.Tenant, uid: str, iid: str) -> WidgetResult:
    """The instance's result for this reader, in this reader's scope (the owner's scope is never borrowed)."""
    r = _visible_row(tenant.tenant_id, uid, iid)
    _, rev, notes = _revision_for(tenant.tenant_id, uid, r)
    try:
        res = execute.evaluate(
            tenant, uid, r["logical_id"], rev, r["saved_config"], instance_id=iid
        )
    except validators.ConfigError as exc:
        raise HTTPException(422, str(exc)) from exc
    if notes:
        res.limitations = [*notes, *res.limitations]
    return res
