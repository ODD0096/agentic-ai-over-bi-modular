"""Immutable prompt revisions and their lifecycle (Step 03 §4.3-§4.4, §8.2; S03-A3-06, -15, -18).

Tables, in ``platform_store`` next to ``org_prompt_override`` (run-time ``IF NOT EXISTS`` DDL like the other stores):

- ``prompt_revision`` -- one row per revision of a prompt key for an organisation (``tenant_id``) or a snapshot of a
  shipped file (``tenant_id='*'``, ``origin='shipped'``). The body, its ``body_sha256``, the key, the organisation,
  the author and the number are immutable (a trigger refuses the change); only the lifecycle columns move.
- ``prompt_revision_event`` -- append-only: every transition with actor, reason and detail.
- ``prompt_active_alias`` -- per organisation and key, the one active revision (``NULL`` = the shipped file); changed
  only by compare-and-swap in a transaction (activate, rollback, retire).
- ``agent_eval_run`` -- append-only test reports pinned to the revision's body hash and the suite digest (AR-37).
- ``prompt_migration_report`` -- append-only: what the snapshot of ``org_prompt_override`` imported.
- ``org_agent_setting`` -- an organisation switching a logical agent off (with a reason).
- ``agent_tool_denial`` -- append-only: every tool the policy refused.

Lifecycle: ``draft`` → (tests pass) ``tested`` → ``in_review`` → ``approved`` → ``active`` → ``retired``. An edit is a
new revision. For a decision-critical prompt (one the decision preparer or the workflow reviewer runs on) the
approver and the activator must not be its author (four-eyes). The locked platform policy has no organisation
revisions. A new run uses the active revision; a running one keeps its pin (resolver).
"""

from __future__ import annotations

import difflib
import hashlib
import json
import threading
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from fastapi import HTTPException
from psycopg.rows import dict_row

from auto_ontology.server import agents_registry, tenancy

from . import policy

GLOBAL = "*"
STATUSES = ("draft", "tested", "in_review", "approved", "active", "retired")
LOCKED_KEYS = frozenset({"platform/ff_core_governance"})

DDL = """
CREATE SEQUENCE IF NOT EXISTS prompt_revision_seq;
CREATE TABLE IF NOT EXISTS prompt_revision (
    id text PRIMARY KEY DEFAULT ('prv-' || lpad(nextval('prompt_revision_seq')::text, 6, '0')),
    tenant_id text NOT NULL, prompt_key text NOT NULL, revision int, origin text NOT NULL
        CHECK (origin IN ('author', 'legacy_import', 'shipped')),
    body text NOT NULL, body_sha256 text NOT NULL, parent_revision_id text, decision_critical boolean NOT NULL,
    status text NOT NULL CHECK (status IN ('draft', 'tested', 'in_review', 'approved', 'active', 'retired')),
    author_id text NOT NULL, reason text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    policy_findings jsonb NOT NULL DEFAULT '[]', eval_run_id text, approved_by text, approved_at timestamptz,
    activated_by text, activated_at timestamptz, revoked boolean NOT NULL DEFAULT false,
    model_profile text, tool_policy_version text, updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS prompt_revision_number ON prompt_revision (tenant_id, prompt_key, revision)
    WHERE origin <> 'shipped';
CREATE INDEX IF NOT EXISTS prompt_revision_key ON prompt_revision (tenant_id, prompt_key, created_at DESC);
CREATE TABLE IF NOT EXISTS prompt_revision_event (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, revision_id text, prompt_key text NOT NULL,
    action text NOT NULL, from_status text, to_status text, actor_id text NOT NULL, reason text NOT NULL,
    detail jsonb NOT NULL DEFAULT '{}', at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS prompt_revision_event_key ON prompt_revision_event (tenant_id, prompt_key, id);
CREATE TABLE IF NOT EXISTS prompt_active_alias (
    tenant_id text NOT NULL, prompt_key text NOT NULL, revision_id text, alias_version int NOT NULL DEFAULT 1,
    set_by text NOT NULL, set_at timestamptz NOT NULL DEFAULT now(), reason text NOT NULL,
    PRIMARY KEY (tenant_id, prompt_key)
);
CREATE SEQUENCE IF NOT EXISTS agent_eval_run_seq;
CREATE TABLE IF NOT EXISTS agent_eval_run (
    id text PRIMARY KEY DEFAULT ('evr-' || lpad(nextval('agent_eval_run_seq')::text, 6, '0')),
    tenant_id text NOT NULL, prompt_key text, revision_id text, body_sha256 text, agent_ids text[] NOT NULL DEFAULT '{}',
    suite_digest text NOT NULL, passed boolean NOT NULL, total int NOT NULL, failures jsonb NOT NULL DEFAULT '[]',
    cases jsonb NOT NULL DEFAULT '[]', by_user text NOT NULL, at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS prompt_migration_report (
    id bigserial PRIMARY KEY, tenant_id text, run_by text NOT NULL, dry_run boolean NOT NULL,
    imported jsonb NOT NULL, skipped jsonb NOT NULL, note text NOT NULL, at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS org_agent_setting (
    tenant_id text NOT NULL, agent_id text NOT NULL, enabled boolean NOT NULL, by_user text NOT NULL,
    reason text NOT NULL, at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, agent_id)
);
CREATE TABLE IF NOT EXISTS agent_tool_denial (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, agent_id text NOT NULL, origin text NOT NULL, tool text NOT NULL,
    reason text NOT NULL, at timestamptz NOT NULL DEFAULT now()
);
CREATE OR REPLACE FUNCTION prompt_revision_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'prompt_revision is never deleted'; END IF;
  IF NEW.body IS DISTINCT FROM OLD.body OR NEW.body_sha256 IS DISTINCT FROM OLD.body_sha256
     OR NEW.prompt_key IS DISTINCT FROM OLD.prompt_key OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
     OR NEW.author_id IS DISTINCT FROM OLD.author_id OR NEW.revision IS DISTINCT FROM OLD.revision
     OR NEW.origin IS DISTINCT FROM OLD.origin OR NEW.parent_revision_id IS DISTINCT FROM OLD.parent_revision_id THEN
    RAISE EXCEPTION 'a prompt revision is immutable: write a new revision';
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS prompt_revision_ro ON prompt_revision;
CREATE TRIGGER prompt_revision_ro BEFORE UPDATE OR DELETE ON prompt_revision
    FOR EACH ROW EXECUTE FUNCTION prompt_revision_immutable();
CREATE OR REPLACE FUNCTION ai_governance_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END $$;
""" + "".join(
    f"DROP TRIGGER IF EXISTS {t}_ro ON {t}; CREATE TRIGGER {t}_ro BEFORE UPDATE OR DELETE ON {t} "
    f"FOR EACH ROW EXECUTE FUNCTION ai_governance_append_only();"
    for t in (
        "prompt_revision_event",
        "agent_eval_run",
        "prompt_migration_report",
        "agent_tool_denial",
    )
)

_ready: set[str] = set()
_lock = threading.Lock()
_snapped: set[tuple[str, str]] = set()


def ensure() -> None:
    if tenancy.DB in _ready:
        return
    with _lock:
        if tenancy.DB in _ready:
            return
        from auto_ontology.server.packs import admin  # noqa: PLC0415

        admin._ensure()  # noqa: SLF001 — org_admin_audit, where every prompt change is also listed
        with psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True) as c:
            c.execute("SELECT pg_advisory_lock(hashtext('ai_governance_ddl'))")
            try:
                c.execute(DDL)
            finally:
                c.execute("SELECT pg_advisory_unlock(hashtext('ai_governance_ddl'))")
        _ready.add(tenancy.DB)


@contextmanager
def conn() -> Iterator[psycopg.Connection]:
    ensure()
    with psycopg.connect(
        tenancy._dsn(tenancy.DB),
        autocommit=True,
        row_factory=dict_row,
        connect_timeout=5,
    ) as c:
        yield c


@contextmanager
def tx() -> Iterator[psycopg.Cursor]:
    ensure()
    with psycopg.connect(
        tenancy._dsn(tenancy.DB), row_factory=dict_row, connect_timeout=5
    ) as c:
        with c.cursor() as cur:
            yield cur


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _jsonable(r: dict[str, Any] | None) -> dict[str, Any] | None:
    if r is None:
        return None
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in r.items()}


# ----------------------------------------------------------------------------------------------- keys


def prompt_files() -> dict[str, dict[str, Any]]:
    from auto_ontology.server.packs import library  # noqa: PLC0415

    return library._prompt_files()  # noqa: SLF001


def shipped_body(key: str) -> str:
    f = prompt_files().get(key)
    if not f:
        raise KeyError(key)
    return f["path"].read_text()


def _expand(key: str) -> list[str]:
    if "{module}" not in key:
        return [key]
    files = prompt_files()
    return sorted(
        k
        for k in files
        if k.split("/", 1)[1] == key.split("/", 1)[1] and not k.startswith("platform/")
    )


def critical_keys() -> frozenset[str]:
    """The prompt keys a decision-critical agent runs on (four-eyes; no silent fallback)."""
    out: set[str] = set()
    for a in agents_registry.CATALOG:
        if a.decision_critical:
            for _, k in _layers(a):
                out.update(_expand(k))
    return frozenset(out)


def _layers(a: agents_registry.LogicalAgent) -> list[tuple[int, str]]:
    """Every prompt layer an agent runs on, in all its modes (the decision preparer's alternative route too)."""
    from . import resolver  # noqa: PLC0415

    modes = [x for (aid, _m), ls in resolver.MODES.items() if aid == a.id for x in ls]
    return [*a.prompt_layers, *modes]


def is_critical(key: str) -> bool:
    return key in critical_keys()


def agents_using(key: str) -> list[str]:
    out = []
    for a in agents_registry.CATALOG:
        keys = {x for _, k in _layers(a) for x in _expand(k)} | set(a.candidate_prompts)
        if key in keys:
            out.append(a.id)
    return out


# ----------------------------------------------------------------------------------------------- reading


def shipped_snapshot(key: str, body: str | None = None) -> dict[str, Any]:
    """The shipped file as a revision row (``tenant_id='*'``), so a run pinned to it stays reproducible after the
    file changes. Deterministic id per (key, body hash); written once."""
    body = shipped_body(key) if body is None else body
    h = sha256(body)
    rid = "shp-" + sha256(f"{key}\n{h}")[:20]
    if (tenancy.DB, rid) not in _snapped:
        with conn() as c:
            c.execute(
                """INSERT INTO prompt_revision (id, tenant_id, prompt_key, revision, origin, body, body_sha256,
                             decision_critical, status, author_id, reason, approved_by, approved_at)
                         VALUES (%s,%s,%s,NULL,'shipped',%s,%s,%s,'active','system:shipped',
                                 'The prompt file shipped with the platform.','system:shipped',now())
                         ON CONFLICT (id) DO NOTHING""",
                (rid, GLOBAL, key, body, h, is_critical(key)),
            )
        _snapped.add((tenancy.DB, rid))
    return {
        "id": rid,
        "tenant_id": GLOBAL,
        "prompt_key": key,
        "origin": "shipped",
        "body": body,
        "body_sha256": h,
        "status": "active",
        "revoked": False,
        "approved_by": "system:shipped",
    }


def get(tenant_id: str, rid: str) -> dict[str, Any]:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM prompt_revision WHERE id=%s AND tenant_id IN (%s, %s)",
            (rid, tenant_id, GLOBAL),
        ).fetchone()
    if not r:
        raise HTTPException(404, "No such prompt revision in your organisation.")
    return r


def by_ids(ids: list[str]) -> dict[str, dict[str, Any]]:
    with conn() as c:
        return {
            r["id"]: r
            for r in c.execute(
                "SELECT * FROM prompt_revision WHERE id = ANY(%s)", (ids,)
            ).fetchall()
        }


def active(tenant_id: str, key: str) -> dict[str, Any] | None:
    """The organisation's active approved revision of *key*, or None (the shipped file). Raises on a store error: the
    caller decides whether that may fall back (non-critical) or must stop (a critical run)."""
    with conn() as c:
        r = c.execute(
            """SELECT r.* FROM prompt_active_alias a JOIN prompt_revision r ON r.id = a.revision_id
                         WHERE a.tenant_id=%s AND a.prompt_key=%s""",
            (tenant_id, key),
        ).fetchone()
    if r is None:
        return None
    if (
        r["status"] != "active"
        or not r["approved_by"]
        or r["revoked"]
        or r["body_sha256"] != sha256(r["body"])
    ):
        raise RuntimeError(
            f"the active alias of {key} points at revision {r['id']} which is not an approved, "
            "intact, active revision"
        )
    return r


def alias(tenant_id: str, key: str) -> dict[str, Any] | None:
    with conn() as c:
        return c.execute(
            "SELECT * FROM prompt_active_alias WHERE tenant_id=%s AND prompt_key=%s",
            (tenant_id, key),
        ).fetchone()


def history(tenant_id: str, key: str) -> dict[str, Any]:
    with conn() as c:
        revs = c.execute(
            """SELECT id, prompt_key, revision, origin, body_sha256, parent_revision_id, decision_critical,
                                   status, author_id, reason, created_at, policy_findings, eval_run_id, approved_by,
                                   approved_at, activated_by, activated_at, revoked
                            FROM prompt_revision WHERE tenant_id=%s AND prompt_key=%s ORDER BY revision DESC""",
            (tenant_id, key),
        ).fetchall()
        events = c.execute(
            "SELECT * FROM prompt_revision_event WHERE tenant_id=%s AND prompt_key=%s ORDER BY id DESC "
            "LIMIT 100",
            (tenant_id, key),
        ).fetchall()
        evals = c.execute(
            "SELECT id, revision_id, body_sha256, suite_digest, passed, total, failures, by_user, at "
            "FROM agent_eval_run WHERE tenant_id=%s AND prompt_key=%s ORDER BY at DESC LIMIT 50",
            (tenant_id, key),
        ).fetchall()
    a = alias(tenant_id, key)
    return {
        "key": key,
        "critical": is_critical(key),
        "locked": key in LOCKED_KEYS,
        "agents": agents_using(key),
        "active_revision_id": (a or {}).get("revision_id"),
        "alias_version": (a or {}).get("alias_version", 0),
        "shipped_sha256": sha256(shipped_body(key)),
        "revisions": [_jsonable(r) for r in revs],
        "events": [_jsonable(e) for e in events],
        "evals": [_jsonable(e) for e in evals],
    }


def diff(tenant_id: str, rid: str, against: str | None = None) -> dict[str, Any]:
    """A unified diff of a revision against another revision, its parent, or the shipped file."""
    r = get(tenant_id, rid)
    if against and against != "shipped":
        base, label = get(tenant_id, against)["body"], against
    elif against is None and r["parent_revision_id"]:
        base, label = (
            get(tenant_id, r["parent_revision_id"])["body"],
            r["parent_revision_id"],
        )
    else:
        base, label = shipped_body(r["prompt_key"]), "shipped"
    lines = list(
        difflib.unified_diff(
            base.splitlines(),
            r["body"].splitlines(),
            fromfile=label,
            tofile=rid,
            lineterm="",
            n=2,
        )
    )
    return {
        "revision_id": rid,
        "against": label,
        "diff": lines,
        "added": sum(1 for x in lines if x.startswith("+") and not x.startswith("+++")),
        "removed": sum(
            1 for x in lines if x.startswith("-") and not x.startswith("---")
        ),
    }


# ----------------------------------------------------------------------------------------------- transitions


def _event(
    cur: Any,
    tenant_id: str,
    rid: str | None,
    key: str,
    action: str,
    frm: str | None,
    to: str | None,
    actor: str,
    reason: str,
    detail: dict[str, Any] | None = None,
) -> None:
    cur.execute(
        """INSERT INTO prompt_revision_event (tenant_id, revision_id, prompt_key, action, from_status, to_status,
                       actor_id, reason, detail) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            tenant_id,
            rid,
            key,
            action,
            frm,
            to,
            actor,
            reason,
            json.dumps(detail or {}, default=str),
        ),
    )
    # the organisation's admin audit trail lists prompt changes as before, in the same transaction
    cur.execute(
        "INSERT INTO org_admin_audit (tenant_id, actor, action, subject, detail, reason) "
        "VALUES (%s,%s,%s,%s,%s,%s)",
        (
            tenant_id,
            actor,
            f"prompt_{action}",
            key,
            json.dumps({"revision": rid, **(detail or {})}, default=str),
            reason,
        ),
    )


def _reason(text: str | None) -> str:
    t = " ".join((text or "").split())
    if len(t) < 5:
        raise HTTPException(422, "Give a reason (at least 5 characters).")
    return t[:500]


def create_draft(
    tenant_id: str,
    key: str,
    body: str,
    author: str,
    reason: str,
    *,
    parent_revision_id: str | None = None,
    origin: str = "author",
) -> dict[str, Any]:
    """A new immutable draft of *key* for the organisation (an edit of an earlier revision is a new revision)."""
    reason = _reason(reason)
    if key not in prompt_files():
        raise HTTPException(404, "No such prompt.")
    if key in LOCKED_KEYS:
        raise HTTPException(
            422,
            "The platform security policy is locked: organisations cannot change it.",
        )
    body = (body or "").strip()
    findings = [
        v.public() for v in policy.check_prompt_text(body, shipped=shipped_body(key))
    ]
    with tx() as cur:
        cur.execute(
            "SELECT pg_advisory_xact_lock(hashtext('prompt_revision:' || %s || ':' || %s))",
            (tenant_id, key),
        )
        n = cur.execute(
            "SELECT coalesce(max(revision), 0) + 1 AS n FROM prompt_revision WHERE tenant_id=%s "
            "AND prompt_key=%s AND origin <> 'shipped'",
            (tenant_id, key),
        ).fetchone()["n"]
        if parent_revision_id:
            p = cur.execute(
                "SELECT id FROM prompt_revision WHERE id=%s AND tenant_id IN (%s,%s) AND prompt_key=%s",
                (parent_revision_id, tenant_id, GLOBAL, key),
            ).fetchone()
            if not p:
                raise HTTPException(
                    422, "The parent revision is not a revision of this prompt."
                )
        r = cur.execute(
            """INSERT INTO prompt_revision (tenant_id, prompt_key, revision, origin, body, body_sha256,
                               parent_revision_id, decision_critical, status, author_id, reason, policy_findings,
                               tool_policy_version) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'draft',%s,%s,%s,%s) RETURNING *""",
            (
                tenant_id,
                key,
                n,
                origin,
                body,
                sha256(body),
                parent_revision_id,
                is_critical(key),
                author,
                reason,
                json.dumps(findings),
                policy.POLICY_VERSION,
            ),
        ).fetchone()
        _event(
            cur,
            tenant_id,
            r["id"],
            key,
            "drafted",
            None,
            "draft",
            author,
            reason,
            {
                "revision": n,
                "sha256": r["body_sha256"],
                "origin": origin,
                "policy_findings": len(findings),
            },
        )
    return _jsonable(r)


def _move(
    tenant_id: str,
    rid: str,
    frm: tuple[str, ...],
    to: str,
    actor: str,
    reason: str,
    action: str,
    sets: str = "",
    args: tuple = (),
    detail: dict[str, Any] | None = None,
) -> dict[str, Any]:
    with tx() as cur:
        r = cur.execute(
            "SELECT * FROM prompt_revision WHERE id=%s AND tenant_id=%s FOR UPDATE",
            (rid, tenant_id),
        ).fetchone()
        if not r:
            raise HTTPException(404, "No such prompt revision in your organisation.")
        if r["status"] not in frm:
            raise HTTPException(
                409,
                f"The revision is {r['status']}; {action} needs {' or '.join(frm)}.",
            )
        r = cur.execute(
            f"UPDATE prompt_revision SET status=%s, updated_at=now(){sets} WHERE id=%s RETURNING *",
            (to, *args, rid),
        ).fetchone()
        _event(
            cur,
            tenant_id,
            rid,
            r["prompt_key"],
            action,
            frm[0] if len(frm) == 1 else None,
            to,
            actor,
            reason,
            detail,
        )
    return _jsonable(r)


def evaluate(tenant_id: str, rid: str, by: str) -> dict[str, Any]:
    """Run the policy check and the deterministic eval suite of every agent that uses the prompt, on exactly this
    revision. The report is pinned to the body hash and the suite digest; a draft that passes becomes ``tested``."""
    from . import evals  # noqa: PLC0415

    r = get(tenant_id, rid)
    if r["tenant_id"] != tenant_id:
        raise HTTPException(409, "A shipped prompt is not tested here.")
    violations = [
        v.public()
        for v in policy.check_prompt_text(
            r["body"], shipped=shipped_body(r["prompt_key"])
        )
    ]
    agent_ids = agents_using(r["prompt_key"])
    suite = evals.run_suite(agent_ids)
    failures = [
        {"case": "POLICY", "detail": v["reason"], "code": v["code"]} for v in violations
    ] + [
        {"case": c["id"], "detail": c.get("detail", "")}
        for c in suite["results"]
        if not c["pass"]
    ]
    passed = not failures
    with tx() as cur:
        ev = cur.execute(
            """INSERT INTO agent_eval_run (tenant_id, prompt_key, revision_id, body_sha256, agent_ids,
                               suite_digest, passed, total, failures, cases, by_user)
                            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (
                tenant_id,
                r["prompt_key"],
                rid,
                r["body_sha256"],
                agent_ids,
                suite["digest"],
                passed,
                len(suite["results"]) + 1,
                json.dumps(failures),
                json.dumps(
                    [
                        {"id": c["id"], "kind": c["kind"], "pass": c["pass"]}
                        for c in suite["results"]
                    ]
                ),
                by,
            ),
        ).fetchone()
        if passed and r["status"] == "draft":
            cur.execute(
                "UPDATE prompt_revision SET status='tested', eval_run_id=%s, updated_at=now() WHERE id=%s",
                (ev["id"], rid),
            )
            _event(
                cur,
                tenant_id,
                rid,
                r["prompt_key"],
                "tested",
                "draft",
                "tested",
                by,
                f"Eval {ev['id']} passed ({ev['total']} checks)",
                {"eval_run": ev["id"], "suite": suite["digest"]},
            )
        elif not passed:
            _event(
                cur,
                tenant_id,
                rid,
                r["prompt_key"],
                "test_failed",
                r["status"],
                r["status"],
                by,
                f"Eval {ev['id']} failed ({len(failures)} failures)",
                {"eval_run": ev["id"]},
            )
    return {"eval_run": _jsonable(ev), "revision": _jsonable(get(tenant_id, rid))}


def submit(tenant_id: str, rid: str, by: str, reason: str) -> dict[str, Any]:
    return _move(
        tenant_id, rid, ("tested",), "in_review", by, _reason(reason), "submitted"
    )


def _passed_eval(tenant_id: str, r: dict[str, Any]) -> dict[str, Any] | None:
    from . import evals  # noqa: PLC0415

    digest = evals.run_suite(agents_using(r["prompt_key"]), digest_only=True)["digest"]
    with conn() as c:
        return c.execute(
            """SELECT * FROM agent_eval_run WHERE tenant_id=%s AND revision_id=%s AND body_sha256=%s
                            AND suite_digest=%s AND passed ORDER BY at DESC LIMIT 1""",
            (tenant_id, r["id"], r["body_sha256"], digest),
        ).fetchone()


def _four_eyes(r: dict[str, Any], by: str, what: str) -> None:
    if r["decision_critical"] and by == r["author_id"]:
        raise HTTPException(
            403,
            f"Four-eyes: the author of a decision-critical prompt cannot {what} it. An "
            "independent reviewer must.",
        )


def _policy_clean(r: dict[str, Any]) -> None:
    v = policy.check_prompt_text(r["body"], shipped=shipped_body(r["prompt_key"]))
    if v:
        raise HTTPException(
            422,
            {
                "code": "POLICY_CONFLICT",
                "message": "The prompt conflicts with the locked platform policy.",
                "violations": [x.public() for x in v],
            },
        )


def approve(tenant_id: str, rid: str, by: str, reason: str) -> dict[str, Any]:
    reason = _reason(reason)
    r = get(tenant_id, rid)
    _four_eyes(r, by, "approve")
    _policy_clean(r)
    ev = _passed_eval(tenant_id, r)
    if not ev:
        raise HTTPException(
            409,
            "No passed test of exactly this revision with the current eval suite: run the tests "
            "first (an edited prompt is a new revision and needs its own test).",
        )
    return _move(
        tenant_id,
        rid,
        ("in_review",),
        "approved",
        by,
        reason,
        "approved",
        ", approved_by=%s, approved_at=now()",
        (by,),
        {"eval_run": ev["id"]},
    )


def activate(
    tenant_id: str,
    rid: str,
    by: str,
    reason: str,
    *,
    expected_current: str | None = "__any__",
    action: str = "activated",
) -> dict[str, Any]:
    """Point the organisation's alias at an approved revision (compare-and-swap on the current one). New runs use it;
    runs already pinned keep their revision."""
    reason = _reason(reason)
    r = get(tenant_id, rid)
    if r["tenant_id"] != tenant_id:
        raise HTTPException(
            409,
            "Only your organisation's revisions are activated; the shipped file needs no alias.",
        )
    _four_eyes(r, by, "activate")
    _policy_clean(r)
    if r["status"] not in ("approved",) or not r["approved_by"] or r["revoked"]:
        raise HTTPException(
            409, f"Only an approved revision is activated (this one is {r['status']})."
        )
    key = r["prompt_key"]
    with tx() as cur:
        cur.execute(
            "SELECT pg_advisory_xact_lock(hashtext('prompt_alias:' || %s || ':' || %s))",
            (tenant_id, key),
        )
        cur_alias = cur.execute(
            "SELECT * FROM prompt_active_alias WHERE tenant_id=%s AND prompt_key=%s FOR UPDATE",
            (tenant_id, key),
        ).fetchone()
        current = (cur_alias or {}).get("revision_id")
        if expected_current != "__any__" and expected_current != current:
            raise HTTPException(
                409,
                {
                    "code": "STALE_VERSION",
                    "message": "The active revision changed since you opened it.",
                    "current": current,
                },
            )
        if current and current != rid:
            cur.execute(
                "UPDATE prompt_revision SET status='approved', updated_at=now() WHERE id=%s AND status='active'",
                (current,),
            )
            _event(
                cur,
                tenant_id,
                current,
                key,
                "superseded",
                "active",
                "approved",
                by,
                reason,
                {"by": rid},
            )
        cur.execute(
            "UPDATE prompt_revision SET status='active', activated_by=%s, activated_at=now(), updated_at=now() "
            "WHERE id=%s",
            (by, rid),
        )
        cur.execute(
            """INSERT INTO prompt_active_alias (tenant_id, prompt_key, revision_id, set_by, reason)
                       VALUES (%s,%s,%s,%s,%s) ON CONFLICT (tenant_id, prompt_key) DO UPDATE SET
                       revision_id=EXCLUDED.revision_id, alias_version=prompt_active_alias.alias_version+1,
                       set_by=EXCLUDED.set_by, set_at=now(), reason=EXCLUDED.reason""",
            (tenant_id, key, rid, by, reason),
        )
        _event(
            cur,
            tenant_id,
            rid,
            key,
            action,
            "approved",
            "active",
            by,
            reason,
            {"previous": current},
        )
    return _jsonable(get(tenant_id, rid))


def _point_to_shipped(
    cur: Any, tenant_id: str, key: str, by: str, reason: str, current: str | None
) -> None:
    if current:
        cur.execute(
            "UPDATE prompt_revision SET status='approved', updated_at=now() WHERE id=%s AND status='active'",
            (current,),
        )
    cur.execute(
        """INSERT INTO prompt_active_alias (tenant_id, prompt_key, revision_id, set_by, reason)
                   VALUES (%s,%s,NULL,%s,%s) ON CONFLICT (tenant_id, prompt_key) DO UPDATE SET revision_id=NULL,
                   alias_version=prompt_active_alias.alias_version+1, set_by=EXCLUDED.set_by, set_at=now(),
                   reason=EXCLUDED.reason""",
        (tenant_id, key, by, reason),
    )
    _event(
        cur,
        tenant_id,
        None,
        key,
        "rolled_back_to_shipped",
        "active",
        None,
        by,
        reason,
        {"previous": current},
    )


def rollback(
    tenant_id: str,
    key: str,
    by: str,
    reason: str,
    *,
    expected_current: str | None = "__any__",
) -> dict[str, Any]:
    """Switch the alias to the previously active approved revision (or the shipped file when there is none)."""
    reason = _reason(reason)
    a = alias(tenant_id, key)
    current = (a or {}).get("revision_id")
    if expected_current != "__any__" and expected_current != current:
        raise HTTPException(
            409,
            {
                "code": "STALE_VERSION",
                "message": "The active revision changed.",
                "current": current,
            },
        )
    if not current:
        raise HTTPException(
            409, "The shipped prompt is already in use: nothing to roll back."
        )
    with (
        conn() as c
    ):  # the revision that was active before the current one was first activated (a stack, no toggle)
        prev = c.execute(
            """SELECT e.revision_id FROM prompt_revision_event e JOIN prompt_revision r ON r.id=e.revision_id
                            WHERE e.tenant_id=%s AND e.prompt_key=%s AND e.action IN ('activated','rolled_back')
                            AND e.revision_id <> %s AND r.status='approved' AND NOT r.revoked
                            AND e.id < (SELECT min(id) FROM prompt_revision_event WHERE tenant_id=%s AND prompt_key=%s
                                        AND revision_id=%s AND action='activated')
                            ORDER BY e.id DESC LIMIT 1""",
            (tenant_id, key, current, tenant_id, key, current),
        ).fetchone()
    if prev:  # four-eyes applies to the revision rolled back to as to any activation
        return {
            "revision": activate(
                tenant_id,
                prev["revision_id"],
                by,
                reason,
                expected_current=current,
                action="rolled_back",
            ),
            "to": prev["revision_id"],
        }
    with tx() as cur:
        cur.execute(
            "SELECT pg_advisory_xact_lock(hashtext('prompt_alias:' || %s || ':' || %s))",
            (tenant_id, key),
        )
        _point_to_shipped(cur, tenant_id, key, by, reason, current)
    return {"revision": None, "to": "shipped"}


def retire(
    tenant_id: str, rid: str, by: str, reason: str, *, revoke: bool = False
) -> dict[str, Any]:
    """Retire a revision; an active one hands over to the previously active approved revision or the shipped file.
    ``revoke`` (a safety revocation) also stops runs pinned to it: they are re-pinned before they call the model."""
    reason = _reason(reason)
    r = get(tenant_id, rid)
    if r["tenant_id"] != tenant_id:
        raise HTTPException(409, "A shipped prompt is not retired here.")
    if r["status"] == "active":
        rollback(tenant_id, r["prompt_key"], by, reason, expected_current=rid)
    out = _move(
        tenant_id,
        rid,
        ("draft", "tested", "in_review", "approved"),
        "retired",
        by,
        reason,
        "revoked" if revoke else "retired",
        ", revoked=%s",
        (revoke,),
        {"revoke": revoke},
    )
    return out


# ----------------------------------------------------------------------------------------------- agents on/off


def agent_enabled(tenant_id: str, agent_id: str) -> bool:
    """Whether the organisation has switched a logical agent off (default: on). Raises on a store error."""
    with conn() as c:
        r = c.execute(
            "SELECT enabled FROM org_agent_setting WHERE tenant_id=%s AND agent_id=%s",
            (tenant_id, agent_id),
        ).fetchone()
    return True if r is None else bool(r["enabled"])


def set_agent_enabled(
    tenant_id: str, agent_id: str, enabled: bool, by: str, reason: str
) -> dict[str, Any]:
    reason = _reason(reason)
    a = agents_registry.logical_for(agent_id)
    if a is None or a.id != agent_id:
        raise HTTPException(404, "No such agent.")
    with tx() as cur:
        cur.execute(
            """INSERT INTO org_agent_setting (tenant_id, agent_id, enabled, by_user, reason) VALUES (%s,%s,%s,%s,%s)
                       ON CONFLICT (tenant_id, agent_id) DO UPDATE SET enabled=EXCLUDED.enabled, by_user=EXCLUDED.by_user,
                       reason=EXCLUDED.reason, at=now()""",
            (tenant_id, agent_id, enabled, by, reason),
        )
        cur.execute(
            "INSERT INTO org_admin_audit (tenant_id, actor, action, subject, detail, reason) VALUES "
            "(%s,%s,%s,%s,%s,%s)",
            (
                tenant_id,
                by,
                "agent_switched",
                agent_id,
                json.dumps({"enabled": enabled}),
                reason,
            ),
        )
    return {"agent_id": agent_id, "enabled": enabled}


# ----------------------------------------------------------------------------------------------- migration


MIGRATION_NOTE = (
    "Snapshot of the current org_prompt_override rows into immutable revisions (Step 03 §4.4, §8.2). "
    "org_prompt_override is a mutable current-value table: earlier bodies were overwritten in place and "
    "are NOT reconstructed; runs before this snapshot are labelled LEGACY_UNPINNED. Each import is a "
    "draft (origin legacy_import) pending review; nothing is approved or activated by the migration and "
    "org_prompt_override is left unchanged (no data loss)."
)


def migrate_overrides(
    tenant_id: str | None = None, *, by: str = "system:migration", dry_run: bool = False
) -> dict[str, Any]:
    """Import every current ``org_prompt_override`` row (of one organisation, or all) as a ``legacy_import`` draft.
    Idempotent: a body already imported for that organisation and key is skipped. Returns the report (also stored)."""
    from auto_ontology.server.packs import library  # noqa: PLC0415

    library._ensure()  # noqa: SLF001
    ensure()
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM org_prompt_override"
            + (" WHERE tenant_id=%s" if tenant_id else "")
            + " ORDER BY tenant_id, key",
            ((tenant_id,) if tenant_id else ()),
        ).fetchall()
    files = prompt_files()
    imported, skipped = [], []
    for o in rows:
        h = sha256(o["body"].strip())
        base = {
            "tenant_id": o["tenant_id"],
            "key": o["key"],
            "override_version": o["version"],
            "sha256": h,
            "by_user": o["by_user"],
            "at": o["at"].isoformat() if hasattr(o["at"], "isoformat") else o["at"],
        }
        if o["key"] not in files:
            skipped.append(
                {
                    **base,
                    "why": "the prompt file no longer exists; the override row is kept as it is",
                }
            )
            continue
        with conn() as c:
            dup = c.execute(
                "SELECT id FROM prompt_revision WHERE tenant_id=%s AND prompt_key=%s AND body_sha256=%s "
                "AND origin='legacy_import'",
                (o["tenant_id"], o["key"], h),
            ).fetchone()
        if dup:
            skipped.append({**base, "why": f"already imported as {dup['id']}"})
            continue
        if dry_run:
            imported.append(
                {**base, "revision_id": None, "critical": is_critical(o["key"])}
            )
            continue
        r = create_draft(
            o["tenant_id"],
            o["key"],
            o["body"],
            o["by_user"] or by,
            f"Imported from org_prompt_override v{o['version']} ({o['reason']}); earlier versions not "
            "reconstructed (LEGACY_UNPINNED)",
            origin="legacy_import",
        )
        imported.append(
            {
                **base,
                "revision_id": r["id"],
                "critical": is_critical(o["key"]),
                "runtime_effect_before": (
                    "none: Work read its prompt files directly"
                    if is_critical(o["key"])
                    else "live through packs.library.prompt_text (unchanged until a "
                    "reviewed revision is activated)"
                ),
            }
        )
    with conn() as c:
        rep = c.execute(
            """INSERT INTO prompt_migration_report (tenant_id, run_by, dry_run, imported, skipped, note)
                           VALUES (%s,%s,%s,%s,%s,%s) RETURNING *""",
            (
                tenant_id,
                by,
                dry_run,
                json.dumps(imported, default=str),
                json.dumps(skipped, default=str),
                MIGRATION_NOTE,
            ),
        ).fetchone()
    return {
        "report_id": rep["id"],
        "dry_run": dry_run,
        "overrides_read": len(rows),
        "imported": imported,
        "skipped": skipped,
        "note": MIGRATION_NOTE,
    }


def main(argv: list[str] | None = None) -> int:  # pragma: no cover — operator CLI
    """python -m auto_ontology.server.ai_governance.revisions migrate [--tenant T] [--dry-run]"""
    import argparse  # noqa: PLC0415

    ap = argparse.ArgumentParser(
        description="Prompt revisions: snapshot legacy overrides"
    )
    ap.add_argument("command", choices=["migrate"])
    ap.add_argument("--tenant")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    rep = migrate_overrides(a.tenant, dry_run=a.dry_run)
    print(json.dumps({k: v for k, v in rep.items()}, indent=1, default=str))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
