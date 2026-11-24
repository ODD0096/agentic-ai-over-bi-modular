"""The Widget Registry: definitions, immutable revisions, the published pointer and the lifecycle (Step 02 §4, §7).

Identity: ``logical_id`` (e.g. ``FIN-02``) per organisation; ``revision`` an integer, strictly increasing per logical
id. Revision 1 of a canonical id is the shipped template (``templates/canonical.yaml``, immutable code); an
organisation's own revisions start at 2 and live in ``widget_revision`` (content immutable, trigger-enforced).

Lifecycle of a revision: ``draft → validated → published → superseded | retired``. The published pointer
(``widget_definition.published_revision``) moves atomically under a row lock; it is never a rewrite: rollback moves it
back to an earlier valid revision. A shipped template's honest initial lifecycle is its revision 1 status until the
organisation moves the pointer.

Authority: drafts by editors, publication/retirement/rollback by the organisation's widget publisher (an
administrator), four-eyes on by default (the publisher is not the revision's author); an agent never publishes.
Every change is one append-only, hash-chained audit event; a repeated idempotency key changes nothing.
"""

from __future__ import annotations

import functools
import re
from pathlib import Path
from typing import Any

import yaml
from fastapi import HTTPException

from . import access, store, validators
from .schemas import ReservedEntry, ShippedTemplate, WidgetDefinition

TEMPLATES = Path(__file__).parent / "templates"
TEMPLATE_AUTHOR = "system:template"
DERIVED_AUTHOR = "system:approved_forecast"
#: revisions nobody drafts or publishes: shipped templates and definitions generated from approved forecasts
GENERATED = ("template", "derived")


# ----------------------------------------------------------------------------------------------- shipped content


@functools.lru_cache(maxsize=1)
def templates() -> dict[str, ShippedTemplate]:
    raw = yaml.safe_load((TEMPLATES / "canonical.yaml").read_text())["templates"]
    out = {}
    for t in raw:
        st = ShippedTemplate.model_validate(t)
        out[st.definition.logical_id] = st
    return out


@functools.lru_cache(maxsize=1)
def reserved() -> list[ReservedEntry]:
    raw = yaml.safe_load((TEMPLATES / "reserved.yaml").read_text())["reserved"]
    return [ReservedEntry.model_validate(r) for r in raw]


def _derived(tenant_id: str, lid: str) -> ShippedTemplate | None:
    """A definition generated for this organisation from one of its approved forecasts (``FCST-<prediction>``,
    providers/approved_forecast.py): published revision 1 while the prediction has an approved forecast, and for a
    widget already saved here after it lost it (it then says why it is empty). Never stored, never editable."""
    from .providers import approved_forecast as af  # noqa: PLC0415

    if not af.is_derived(lid):
        return None
    c = af.definition(tenant_id, lid, placed=False)
    if c is None:
        placed = store.q(
            "SELECT 1 FROM widget_instance WHERE tenant_id=%s AND logical_id=%s LIMIT 1",
            (tenant_id, lid),
            one=True,
        )
        c = af.definition(tenant_id, lid, placed=True) if placed else None
    if c is None:
        return None
    return ShippedTemplate(
        lifecycle="published", definition=WidgetDefinition.model_validate(c)
    )


def _shipped(tenant_id: str, lid: str) -> tuple[ShippedTemplate | None, str]:
    """The code-defined revision 1 of an id in this organisation, and its origin (template or derived)."""
    tpl = templates().get(lid)
    if tpl is not None:
        return tpl, "template"
    d = _derived(tenant_id, lid)
    return (d, "derived") if d is not None else (None, "")


def content_of(d: WidgetDefinition) -> dict[str, Any]:
    return d.model_dump(mode="json")


def content_hash(content: dict[str, Any]) -> str:
    return store.sha256(content)


def _template_rev(tpl: ShippedTemplate, origin: str = "template") -> dict[str, Any]:
    c = content_of(tpl.definition)
    pub = tpl.lifecycle == "published"
    author = DERIVED_AUTHOR if origin == "derived" else TEMPLATE_AUTHOR
    return {
        "revision": 1,
        "content": c,
        "content_hash": content_hash(c),
        "origin": origin,
        "status": tpl.lifecycle,
        "created_by": author,
        "created_by_type": "system",
        "on_behalf_of": None,
        "created_at": None,
        "validated_by": author if tpl.lifecycle != "draft" else None,
        "validation_id": None,
        "published_by": author if pub else None,
        "publish_reason": (
            (
                "generated from an approved forecast"
                if origin == "derived"
                else "shipped template v1"
            )
            if pub
            else None
        ),
        "published_at": None,
        "retired_at": None,
    }


# ----------------------------------------------------------------------------------------------- reading


def state(tenant_id: str, logical_id: str) -> dict[str, Any] | None:
    """A definition with every revision and the pointer, or None when the organisation has no such id."""
    tpl, origin = _shipped(tenant_id, logical_id)
    row = store.q(
        "SELECT * FROM widget_definition WHERE tenant_id=%s AND logical_id=%s",
        (tenant_id, logical_id),
        one=True,
    )
    if tpl is None and row is None:
        return None
    revs = store.q(
        "SELECT * FROM widget_revision WHERE tenant_id=%s AND logical_id=%s ORDER BY revision",
        (tenant_id, logical_id),
    )
    published = row["published_revision"] if row else None
    retired = bool(row and row["retired"])
    if tpl is not None:
        r1 = _template_rev(tpl, origin)
        if published is None and tpl.lifecycle == "published":
            published = 1  # the shipped pointer, until the organisation moves it
        if published == 1:
            r1["status"] = (
                "retired"
                if retired
                else (
                    "published"
                    if tpl.lifecycle == "published" or row
                    else tpl.lifecycle
                )
            )
        elif published is not None and tpl.lifecycle == "published":
            r1["status"] = "superseded"
        revs = [r1, *revs]
    return {
        "logical_id": logical_id,
        "origin": origin if tpl else (row or {}).get("origin", "tenant"),
        "published_revision": published,
        "retired": retired,
        "pointer_version": row["pointer_version"] if row else 0,
        "revisions": revs,
    }


def revision(st: dict[str, Any], rev: int) -> dict[str, Any] | None:
    return next((r for r in st["revisions"] if r["revision"] == rev), None)


def published(st: dict[str, Any]) -> dict[str, Any] | None:
    """The revision new placements use: the published pointer, unless the definition is retired."""
    if st["retired"] or st["published_revision"] is None:
        return None
    return revision(st, st["published_revision"])


def _logical_ids(tenant_id: str) -> list[str]:
    from .providers import approved_forecast as af  # noqa: PLC0415

    rows = store.q(
        "SELECT logical_id FROM widget_definition WHERE tenant_id=%s", (tenant_id,)
    )
    return list(
        dict.fromkeys(
            [
                *templates(),
                *af.definitions(tenant_id),
                *(r["logical_id"] for r in rows),
            ]
        )
    )


def _summary(st: dict[str, Any], rev: dict[str, Any]) -> dict[str, Any]:
    c = rev["content"]
    return {
        "logical_id": st["logical_id"],
        "revision": rev["revision"],
        "content_hash": rev["content_hash"],
        "lifecycle": rev["status"],
        "display_name": c["display_name"],
        "description": c["description"],
        "business_question": c["business_question"],
        "category": c["category"],
        "visualization": c["visualization"]["kind"],
        "provider": c["provider"],
        "owner": c["owner"],
        "value_classes": c["status_policy"]["value_classes"],
        "filter_schema": c["filter_schema"],
        "inspector": c["inspector_contract"],
        "allowed_placements": c["allowed_placements"],
        "ai_label_policy": c["ai_label_policy"],
        "release": c.get("release"),
        "tags": c.get("tags") or [],
        "origin": rev["origin"],
        "retired": st["retired"],
    }


def _matches(c: dict[str, Any], q: str) -> bool:
    if not q:
        return True
    hay = " ".join(
        [
            c["logical_id"],
            c["display_name"],
            c["description"],
            c["business_question"],
            *(c.get("tags") or []),
            *(c.get("synonyms") or []),
        ]
    ).lower()
    return all(w in hay for w in re.findall(r"\w+", q.lower()))


def library(
    tenant_id: str,
    user_id: str,
    q: str = "",
    category: str | None = None,
    page: int = 1,
    page_size: int = 24,
) -> dict[str, Any]:
    """The published definitions this person may use (§6.2). A definition they may not read does not appear in the
    results or the counts (§6.2: no title leak through search)."""
    have = access.perms(tenant_id, user_id)
    mods = access.modules_of(tenant_id)
    found = []
    cats: dict[str, int] = {}
    for lid in _logical_ids(tenant_id):
        st = state(tenant_id, lid)
        rev = published(st) if st else None
        if rev is None or not access.can_read(
            rev["content"], tenant_id, user_id, have, mods
        ):
            continue
        c = rev["content"]
        cats[c["category"]] = cats.get(c["category"], 0) + 1
        if (category and c["category"] != category) or not _matches(c, q):
            continue
        found.append(_summary(st, rev))
    page_size = max(1, min(page_size, 50))
    start = (max(page, 1) - 1) * page_size
    return {
        "definitions": found[start : start + page_size],
        "total": len(found),
        "page": page,
        "page_size": page_size,
        "categories": cats,
    }


def readable(
    tenant_id: str, user_id: str, logical_id: str, rev: int | None = None
) -> tuple[dict, dict]:
    """(state, revision) when this person may read it; 404 otherwise (no existence leak). Without ``rev``: the
    published revision; with it: that exact revision (pinned historic use, §4.3)."""
    st = state(tenant_id, logical_id)
    r = None
    if st is not None:
        r = revision(st, rev) if rev is not None else published(st)
    if r is None or not access.can_read(r["content"], tenant_id, user_id):
        raise HTTPException(404, "No such widget.")
    if (
        rev is not None
        and r["status"] in ("draft", "validated")
        and not access.can_edit(tenant_id, user_id)
    ):
        raise HTTPException(
            404, "No such widget."
        )  # an unpublished draft is for editors only
    return st, r


def detail(tenant_id: str, user_id: str, logical_id: str) -> dict[str, Any]:
    st, r = readable(tenant_id, user_id, logical_id)
    return {
        **_summary(st, r),
        "definition": r["content"],
        "published_by": r.get("published_by"),
        "published_at": r.get("published_at"),
        "dependencies": dependencies(r["content"]),
    }


def dependencies(c: dict[str, Any]) -> list[dict[str, str]]:
    out = [{"type": "provider", "ref": c["provider"]["ref"]}]
    out += [
        {
            "type": "metric",
            "ref": m["metric_id"] + (f"@v{m['version']}" if m.get("version") else ""),
        }
        for m in c.get("required_metric_refs") or []
    ]
    out += [
        {"type": "data_product", "ref": d["product_id"]}
        for d in c.get("required_data_product_refs") or []
    ]
    out += [{"type": "refresh", "ref": x} for x in c.get("refresh_dependencies") or []]
    return out


# ----------------------------------------------------------------------------------------------- writing


def _idempotent_revision(
    cur: Any, tenant_id: str, key: str, chash: str
) -> dict[str, Any] | None:
    hit = cur.execute(
        "SELECT * FROM widget_revision WHERE tenant_id=%s AND idempotency_key=%s",
        (tenant_id, key),
    ).fetchone()
    if hit is None:
        return None
    if hit["content_hash"] != chash:
        raise HTTPException(
            409, "This idempotency key was already used for a different definition."
        )
    return store.row(hit)


def _insert_revision(
    cur: Any,
    tenant_id: str,
    lid: str,
    rev: int,
    content: dict[str, Any],
    *,
    origin: str,
    actor: str,
    actor_type: str,
    on_behalf_of: str | None,
    key: str,
) -> dict[str, Any]:
    chash = content_hash(content)
    cur.execute(
        "INSERT INTO widget_revision (tenant_id, logical_id, revision, content, content_hash, origin, status, "
        "created_by, created_by_type, on_behalf_of, idempotency_key) VALUES (%s,%s,%s,%s,%s,%s,'draft',%s,%s,"
        "%s,%s) RETURNING *",
        (
            tenant_id,
            lid,
            rev,
            store.j(content),
            chash,
            origin,
            actor,
            actor_type,
            on_behalf_of,
            key,
        ),
    )
    out = store.row(cur.fetchone())
    for d in dependencies(content):
        cur.execute(
            "INSERT INTO widget_dependency (tenant_id, logical_id, revision, dependency_type, ref) "
            "VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (tenant_id, lid, rev, d["type"], d["ref"]),
        )
    store.audit(
        cur,
        tenant_id,
        "revision_drafted",
        actor_id=actor,
        actor_type=actor_type,
        on_behalf_of=on_behalf_of,
        logical_id=lid,
        revision=rev,
        content_hash=chash,
        payload={"origin": origin},
    )
    return out


def create_definition(
    tenant_id: str,
    actor: str,
    d: WidgetDefinition,
    key: str,
    *,
    actor_type: str = "human",
    origin: str = "tenant",
    on_behalf_of: str | None = None,
) -> dict[str, Any]:
    """A new logical id with its first revision, as a draft. The same idempotency key with the same content returns
    the same revision; a logical id that already exists is a conflict (no duplicate definitions, WL-T01)."""
    from .providers import approved_forecast as af  # noqa: PLC0415

    lid = d.logical_id
    if af.is_derived(lid):
        raise HTTPException(
            409, f"{lid} is generated from an approved forecast: it cannot be drafted."
        )
    if lid in templates() or lid in {r.logical_id for r in reserved()}:
        raise HTTPException(
            409, f"{lid} is a shipped or reserved id: propose a revision of it instead."
        )
    content = content_of(d)
    chash = content_hash(content)
    with store.tx() as cur:
        hit = _idempotent_revision(cur, tenant_id, key, chash)
        if hit:
            return {**hit, "idempotent_replay": True}
        cur.execute(
            "SELECT pg_advisory_xact_lock(hashtext('widget_def:' || %s || ':' || %s))",
            (tenant_id, lid),
        )
        if cur.execute(
            "SELECT 1 FROM widget_definition WHERE tenant_id=%s AND logical_id=%s",
            (tenant_id, lid),
        ).fetchone():
            raise HTTPException(
                409, f"{lid} already exists: propose a new revision of it."
            )
        cur.execute(
            "INSERT INTO widget_definition (tenant_id, logical_id, origin, created_by) VALUES (%s,%s,%s,%s)",
            (tenant_id, lid, origin, actor),
        )
        return _insert_revision(
            cur,
            tenant_id,
            lid,
            1,
            content,
            origin=origin,
            actor=actor,
            actor_type=actor_type,
            on_behalf_of=on_behalf_of,
            key=key,
        )


def create_revision(
    tenant_id: str,
    actor: str,
    lid: str,
    d: WidgetDefinition,
    key: str,
    *,
    actor_type: str = "human",
    origin: str = "tenant",
    on_behalf_of: str | None = None,
) -> dict[str, Any]:
    """A new immutable candidate revision (a draft) of an existing logical id."""
    from .providers import approved_forecast as af  # noqa: PLC0415

    if d.logical_id != lid:
        raise HTTPException(422, "The revision's logical id must be the definition's.")
    if af.is_derived(lid):
        raise HTTPException(
            409,
            f"{lid} is generated from an approved forecast: it is read-only and has no revisions of its own.",
        )
    if state(tenant_id, lid) is None:
        raise HTTPException(404, "No such widget.")
    content = content_of(d)
    chash = content_hash(content)
    with store.tx() as cur:
        hit = _idempotent_revision(cur, tenant_id, key, chash)
        if hit:
            return {**hit, "idempotent_replay": True}
        cur.execute(
            "INSERT INTO widget_definition (tenant_id, logical_id, origin, created_by) VALUES (%s,%s,%s,%s) "
            "ON CONFLICT DO NOTHING",
            (tenant_id, lid, "template" if lid in templates() else origin, actor),
        )
        cur.execute(
            "SELECT * FROM widget_definition WHERE tenant_id=%s AND logical_id=%s FOR UPDATE",
            (tenant_id, lid),
        )
        top = cur.execute(
            "SELECT coalesce(max(revision), 0) AS n FROM widget_revision WHERE tenant_id=%s AND "
            "logical_id=%s",
            (tenant_id, lid),
        ).fetchone()["n"]
        nxt = max(top, 1 if lid in templates() else 0) + 1
        return _insert_revision(
            cur,
            tenant_id,
            lid,
            nxt,
            content,
            origin=origin,
            actor=actor,
            actor_type=actor_type,
            on_behalf_of=on_behalf_of,
            key=key,
        )


def validate(tenant: Any, actor: str, lid: str, rev: int) -> dict[str, Any]:
    """Run the validators (and a live preview in the validator's own scope) on one revision; a passing draft becomes
    validated. A template revision is shipped as it is: validate a revision of it instead."""
    tid = tenant.tenant_id
    st = state(tid, lid)
    r = revision(st, rev) if st else None
    if r is None:
        raise HTTPException(404, "No such widget revision.")
    report = validators.check_definition(
        r["content"],
        tenant,
        access.perms(tid, r["created_by"])
        if r["origin"] not in GENERATED
        else {"fpa:hr:detail"},
    )
    probe: dict[str, Any] = {}
    try:
        from . import execute  # noqa: PLC0415

        res = execute.evaluate(tenant, actor, lid, r, {}, use_cache=False)
        probe = {"data_status": res.data_status, "reason": res.reason}
        report["checks"].append(
            {
                "id": "live_preview",
                "ok": res.data_status != "ERROR",
                "detail": f"{res.data_status}: {res.reason or 'figures returned'}",
            }
        )
    except Exception as exc:  # noqa: BLE001 — a preview that cannot run is recorded as a failed check
        report["checks"].append(
            {
                "id": "live_preview",
                "ok": False,
                "detail": f"preview failed: {exc}"[:300],
            }
        )
    report["ok"] = all(c["ok"] for c in report["checks"])
    report["status"] = "PASS" if report["ok"] else "FAIL"
    vid = "wv-" + store.sha256(f"{tid}:{lid}:{rev}:{actor}:{store.j(report)}")[:16]
    with store.tx() as cur:
        cur.execute(
            "INSERT INTO widget_validation (tenant_id, validation_id, logical_id, revision, validator_version, "
            "status, checks, sample_scope, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT DO NOTHING",
            (
                tid,
                vid,
                lid,
                rev,
                report["validator_version"],
                report["status"],
                store.j(report["checks"]),
                store.j(probe),
                actor,
            ),
        )
        if r["origin"] not in GENERATED and report["ok"] and r["status"] == "draft":
            cur.execute(
                "UPDATE widget_revision SET status='validated', validation_id=%s, validated_by=%s, "
                "validated_at=now() WHERE tenant_id=%s AND logical_id=%s AND revision=%s AND status='draft'",
                (vid, actor, tid, lid, rev),
            )
        store.audit(
            cur,
            tid,
            "validated" if report["ok"] else "validation_failed",
            actor_id=actor,
            logical_id=lid,
            revision=rev,
            content_hash=r["content_hash"],
            payload={"validation_id": vid, "status": report["status"]},
        )
    return {**report, "validation_id": vid, "revision": rev, "probe": probe}


def _lock_definition(cur: Any, tenant_id: str, lid: str, actor: str) -> dict[str, Any]:
    cur.execute(
        "INSERT INTO widget_definition (tenant_id, logical_id, origin, created_by) VALUES (%s,%s,%s,%s) "
        "ON CONFLICT DO NOTHING",
        (tenant_id, lid, _shipped(tenant_id, lid)[1] or "tenant", actor),
    )
    return cur.execute(
        "SELECT * FROM widget_definition WHERE tenant_id=%s AND logical_id=%s FOR UPDATE",
        (tenant_id, lid),
    ).fetchone()


def _replay(cur: Any, tenant_id: str, key: str) -> dict[str, Any] | None:
    hit = cur.execute(
        "SELECT * FROM widget_audit_event WHERE tenant_id=%s AND idempotency_key=%s",
        (tenant_id, key),
    ).fetchone()
    return store.row(hit) if hit else None


def _set_status(
    cur: Any, tenant_id: str, lid: str, rev: int | None, status: str, **cols: Any
) -> None:
    if rev is None or (rev == 1 and _shipped(tenant_id, lid)[0] is not None):
        return  # a template revision's status is derived from the pointer
    sets = ", ".join([f"{k}=%s" for k in cols] + ["status=%s"])
    cur.execute(
        f"UPDATE widget_revision SET {sets} WHERE tenant_id=%s AND logical_id=%s AND revision=%s",  # noqa: S608
        (*cols.values(), status, tenant_id, lid, rev),
    )


def publish(
    tenant_id: str,
    actor: str,
    lid: str,
    rev: int,
    expected_hash: str,
    reason: str,
    key: str,
    *,
    actor_type: str = "human",
) -> dict[str, Any]:
    """Move the published pointer to a validated revision (§7: atomically, with a reason, by the publisher)."""
    if actor_type != "human":
        raise HTTPException(
            403, "An agent proposes widgets; only a person publishes them."
        )
    access.need_publisher(tenant_id, actor)
    with store.tx() as cur:
        done = _replay(cur, tenant_id, key)
        if done:
            return {
                "logical_id": lid,
                "published_revision": done["revision"],
                "idempotent_replay": True,
                "event_id": done["id"],
            }
        d = _lock_definition(cur, tenant_id, lid, actor)
        st = state_in_tx(cur, tenant_id, lid, d)
        r = revision(st, rev) if st else None
        if r is None:
            raise HTTPException(404, "No such widget revision.")
        if r["content_hash"] != expected_hash:
            raise HTTPException(
                409,
                "The revision is not the one you reviewed (its content hash differs).",
            )
        if st["published_revision"] == rev and not st["retired"]:
            raise HTTPException(
                409, f"Revision {rev} is already the published revision."
            )
        if r["origin"] in GENERATED or r["status"] != "validated":
            raise HTTPException(
                409,
                "Only a validated revision can be published (run the validation first).",
            )
        if access.four_eyes() and actor in (r["created_by"], r.get("on_behalf_of")):
            raise HTTPException(
                403, "Four eyes: the person who wrote this revision cannot publish it."
            )
        prev = st["published_revision"]
        if prev is not None and prev != rev:
            _set_status(cur, tenant_id, lid, prev, "superseded")
        _set_status(
            cur,
            tenant_id,
            lid,
            rev,
            "published",
            published_by=actor,
            publish_reason=reason,
        )
        cur.execute(
            "UPDATE widget_revision SET published_at=now() WHERE tenant_id=%s AND logical_id=%s AND "
            "revision=%s",
            (tenant_id, lid, rev),
        )
        cur.execute(
            "UPDATE widget_definition SET published_revision=%s, published_hash=%s, retired=false, "
            "pointer_version=pointer_version+1, updated_at=now() WHERE tenant_id=%s AND logical_id=%s",
            (rev, r["content_hash"], tenant_id, lid),
        )
        ev = store.audit(
            cur,
            tenant_id,
            "published",
            actor_id=actor,
            logical_id=lid,
            revision=rev,
            reason=reason,
            content_hash=r["content_hash"],
            payload={"previous": prev},
            idempotency_key=key,
        )
    _invalidate(tenant_id)
    return {
        "logical_id": lid,
        "published_revision": rev,
        "previous": prev,
        "event_id": ev["id"],
    }


def state_in_tx(
    cur: Any, tenant_id: str, lid: str, d: dict[str, Any]
) -> dict[str, Any] | None:
    """The definition state read inside the caller's transaction (after the row lock)."""
    tpl, origin = _shipped(tenant_id, lid)
    revs = [
        store.row(x)
        for x in cur.execute(
            "SELECT * FROM widget_revision WHERE tenant_id=%s AND logical_id=%s "
            "ORDER BY revision",
            (tenant_id, lid),
        ).fetchall()
    ]
    pub = d["published_revision"]
    if tpl is not None:
        r1 = _template_rev(tpl, origin)
        if pub is None and tpl.lifecycle == "published" and not d["retired"]:
            pub = 1
        revs = [r1, *revs]
    return {
        "logical_id": lid,
        "published_revision": pub,
        "retired": d["retired"],
        "revisions": revs,
        "pointer_version": d["pointer_version"],
    }


def retire(
    tenant_id: str, actor: str, lid: str, reason: str, key: str
) -> dict[str, Any]:
    """Take a definition out of discovery and new placements; pinned historic instances still resolve (WL-08)."""
    access.need_publisher(tenant_id, actor)
    with store.tx() as cur:
        done = _replay(cur, tenant_id, key)
        if done:
            return {"logical_id": lid, "retired": True, "idempotent_replay": True}
        d = _lock_definition(cur, tenant_id, lid, actor)
        st = state_in_tx(cur, tenant_id, lid, d)
        if st is None or st["published_revision"] is None:
            raise HTTPException(409, "Only a published widget can be retired.")
        if d["retired"]:
            raise HTTPException(409, "This widget is already retired.")
        pub = st["published_revision"]
        _set_status(
            cur, tenant_id, lid, pub, "retired", retired_by=actor, retire_reason=reason
        )
        cur.execute(
            "UPDATE widget_revision SET retired_at=now() WHERE tenant_id=%s AND logical_id=%s AND revision=%s",
            (tenant_id, lid, pub),
        )
        cur.execute(
            "UPDATE widget_definition SET retired=true, published_revision=%s, pointer_version="
            "pointer_version+1, updated_at=now() WHERE tenant_id=%s AND logical_id=%s",
            (pub, tenant_id, lid),
        )
        impact = usage_in_tx(cur, tenant_id, lid)
        store.audit(
            cur,
            tenant_id,
            "retired",
            actor_id=actor,
            logical_id=lid,
            revision=pub,
            reason=reason,
            payload={"impact": impact},
            idempotency_key=key,
        )
    _invalidate(tenant_id)
    return {"logical_id": lid, "retired": True, "revision": pub, "impact": impact}


def rollback(
    tenant_id: str, actor: str, lid: str, to_rev: int, reason: str, key: str
) -> dict[str, Any]:
    """Reactivate an earlier published (now superseded or retired) revision: the pointer moves back; nothing is
    rewritten or deleted (§7)."""
    access.need_publisher(tenant_id, actor)
    with store.tx() as cur:
        done = _replay(cur, tenant_id, key)
        if done:
            return {
                "logical_id": lid,
                "published_revision": done["revision"],
                "idempotent_replay": True,
            }
        d = _lock_definition(cur, tenant_id, lid, actor)
        st = state_in_tx(cur, tenant_id, lid, d)
        target = revision(st, to_rev) if st else None
        if target is None:
            raise HTTPException(404, "No such widget revision.")
        was_published = target.get("published_by") is not None
        if not was_published:
            raise HTTPException(
                409, "Roll back only to a revision that was published before."
            )
        prev = st["published_revision"]
        if prev == to_rev and not d["retired"]:
            raise HTTPException(
                409, f"Revision {to_rev} is already the published revision."
            )
        if prev is not None and prev != to_rev:
            _set_status(cur, tenant_id, lid, prev, "superseded")
        _set_status(cur, tenant_id, lid, to_rev, "published")
        cur.execute(
            "UPDATE widget_definition SET published_revision=%s, published_hash=%s, retired=false, "
            "pointer_version=pointer_version+1, updated_at=now() WHERE tenant_id=%s AND logical_id=%s",
            (to_rev, target["content_hash"], tenant_id, lid),
        )
        store.audit(
            cur,
            tenant_id,
            "rolled_back",
            actor_id=actor,
            logical_id=lid,
            revision=to_rev,
            reason=reason,
            content_hash=target["content_hash"],
            payload={"previous": prev},
            idempotency_key=key,
        )
    _invalidate(tenant_id)
    return {"logical_id": lid, "published_revision": to_rev, "previous": prev}


def _invalidate(tenant_id: str) -> None:
    from . import execute  # noqa: PLC0415

    execute.invalidate(tenant_id)


# ----------------------------------------------------------------------------------------------- usage and admin


def usage_in_tx(cur: Any, tenant_id: str, lid: str) -> dict[str, Any]:
    inst = cur.execute(
        "SELECT visibility, source_policy, revision, count(*) AS n FROM widget_instance WHERE "
        "tenant_id=%s AND logical_id=%s GROUP BY 1,2,3",
        (tenant_id, lid),
    ).fetchall()
    pl = cur.execute(
        "SELECT p.host_kind, count(*) AS n FROM widget_placement p JOIN widget_instance i ON "
        "i.tenant_id=p.tenant_id AND i.instance_id=p.instance_id WHERE p.tenant_id=%s AND i.logical_id=%s "
        "GROUP BY 1",
        (tenant_id, lid),
    ).fetchall()
    al = cur.execute(
        "SELECT count(*) AS n FROM widget_legacy_alias WHERE tenant_id=%s AND logical_id=%s",
        (tenant_id, lid),
    ).fetchone()
    return {
        "instances": sum(r["n"] for r in inst),
        "pinned_instances": sum(
            r["n"] for r in inst if r["source_policy"] == "pin_versions"
        ),
        "by_visibility": {r["visibility"]: r["n"] for r in inst},
        "placements": {r["host_kind"]: r["n"] for r in pl},
        "legacy_aliases": al["n"] if al else 0,
    }


def usage(tenant_id: str, actor: str, lid: str) -> dict[str, Any]:
    """The impact graph of one definition (§7 Usage & Dependencies): counts only, never another person's
    configuration or figures."""
    if not (access.can_edit(tenant_id, actor) or access.is_admin(tenant_id, actor)):
        raise HTTPException(403, "Only widget editors and publishers see usage.")
    st = state(tenant_id, lid)
    if st is None:
        raise HTTPException(404, "No such widget.")
    with store.tx() as cur:
        u = usage_in_tx(cur, tenant_id, lid)
    latest = st["revisions"][-1]
    return {
        "logical_id": lid,
        **u,
        "dependencies": dependencies(latest["content"]),
        "metric_dependents_note": "a metric revision changes the result of every instance that is not pinned",
    }


def admin_list(tenant_id: str, actor: str) -> dict[str, Any]:
    """Admin → Widgets (Registry Overview): every definition with its lifecycle, drafts included."""
    if not access.can_edit(tenant_id, actor):
        raise HTTPException(403, "Only widget editors and publishers see the registry.")
    out = []
    have, mods = access.perms(tenant_id, actor), access.modules_of(tenant_id)
    for lid in _logical_ids(tenant_id):
        st = state(tenant_id, lid)
        if st is None:
            continue
        pub = published(st)
        latest = st["revisions"][-1]
        val = store.q(
            "SELECT status, created_at, validation_id FROM widget_validation WHERE tenant_id=%s AND "
            "logical_id=%s AND revision=%s ORDER BY created_at DESC LIMIT 1",
            (tenant_id, lid, latest["revision"]),
            one=True,
        )
        with store.tx() as cur:
            u = usage_in_tx(cur, tenant_id, lid)
        out.append(
            {
                **_summary(st, pub or latest),
                "published_revision": st["published_revision"],
                "latest_revision": latest["revision"],
                "latest_status": latest["status"],
                "latest_hash": latest["content_hash"],
                "latest_author": latest["created_by"],
                "latest_origin": latest["origin"],
                "validation": val,
                "usage": u,
                # why its preview cannot be drawn for this administrator (module or permission), or None
                "preview_blocked": access.why_not_readable((pub or latest)["content"], tenant_id, actor, have, mods),
                "revisions": [
                    {
                        k: r.get(k)
                        for k in (
                            "revision",
                            "status",
                            "origin",
                            "created_by",
                            "content_hash",
                            "published_by",
                            "publish_reason",
                            "created_at",
                        )
                    }
                    for r in st["revisions"]
                ],
            }
        )
    return {
        "definitions": out,
        "reserved": [r.model_dump() for r in reserved()],
        "policy": {
            "four_eyes": access.four_eyes(),
            "publisher": "organisation administrator",
        },
        "me": {
            "can_publish": access.is_admin(tenant_id, actor),
            "can_edit": access.can_edit(tenant_id, actor),
        },
    }


def diff(tenant_id: str, actor: str, lid: str, a: int, b: int) -> dict[str, Any]:
    if not access.can_edit(tenant_id, actor):
        raise HTTPException(
            403, "Only widget editors and publishers compare revisions."
        )
    st = state(tenant_id, lid)
    ra, rb = (revision(st, a), revision(st, b)) if st else (None, None)
    if ra is None or rb is None:
        raise HTTPException(404, "No such widget revision.")
    keys = sorted(set(ra["content"]) | set(rb["content"]))
    return {
        "logical_id": lid,
        "a": a,
        "b": b,
        "changes": [
            {"field": k, "before": ra["content"].get(k), "after": rb["content"].get(k)}
            for k in keys
            if ra["content"].get(k) != rb["content"].get(k)
        ],
    }


def audit_trail(tenant_id: str, actor: str, lid: str) -> list[dict[str, Any]]:
    if not access.can_edit(tenant_id, actor):
        raise HTTPException(
            403, "Only widget editors and publishers read the registry audit."
        )
    return store.q(
        "SELECT id, actor_type, actor_id, on_behalf_of, action, revision, reason, content_hash, occurred_at "
        "FROM widget_audit_event WHERE tenant_id=%s AND logical_id=%s ORDER BY id",
        (tenant_id, lid),
    )
