"""An organisation's own admin view of its dashboards: which modules it uses and what kind of organisation it is (its
profile), which business function each person works in, and which functions each dashboard is pushed to.

Assigning is a draft; publishing pushes it to the people of those functions, with a reason, as a new version, and is
recorded in the audit trail. Until a curated dashboard is published, the functions its module serves see it
(packs/modules.yaml). A shared dashboard someone made is seen by everyone until an administrator pushes it to
functions. Administrators see everything; a person with no function yet sees every dashboard (the admin view lists
them so the admin can assign one)."""

from __future__ import annotations

import json
import math
from typing import Any

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from auto_ontology.server import tenancy

from . import dashboards as D

router = APIRouter()

ENTITY_TYPES = ("commercial", "government", "non_profit")
DDL = """
CREATE TABLE IF NOT EXISTS org_person_function (
    tenant_id text NOT NULL,
    user_id text NOT NULL,
    functions jsonb NOT NULL,
    updated_by text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, user_id)
);
CREATE TABLE IF NOT EXISTS org_dashboard_assignment (
    tenant_id text NOT NULL,
    dashboard_key text NOT NULL,
    draft_functions jsonb,
    draft_by text,
    draft_at timestamptz,
    published_functions jsonb,
    version int NOT NULL DEFAULT 0,
    published_by text,
    published_at timestamptz,
    PRIMARY KEY (tenant_id, dashboard_key)
);
CREATE TABLE IF NOT EXISTS org_admin_audit (
    id bigserial PRIMARY KEY,
    tenant_id text NOT NULL,
    actor text NOT NULL,
    action text NOT NULL,
    subject text,
    detail jsonb,
    reason text,
    at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS org_admin_audit_tenant ON org_admin_audit (tenant_id, at DESC);
-- per organisation and module: which of its dashboards are on by default (and the start one), the default period
-- and the module's settings (e.g. the organisation's thresholds)
CREATE TABLE IF NOT EXISTS org_module_setting (
    tenant_id text NOT NULL,
    module_id text NOT NULL,
    default_dashboards jsonb,
    start_dashboard text,
    default_period text,
    settings jsonb NOT NULL DEFAULT '{}'::jsonb,
    updated_by text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, module_id)
);
-- the module's features the organisation switched off (owner, 20 Nov 2026), by feature code: their dashboards leave
-- the switcher and their agent is not called
ALTER TABLE org_module_setting ADD COLUMN IF NOT EXISTS features_off jsonb NOT NULL DEFAULT '[]'::jsonb;
-- who may use the module (owner, 20 Nov 2026): people (user ids) and business functions. Deny-default since B-04
-- (26 Nov 2026): nobody named = only the CFO and the administrators; grant_current_members() was the transition. Enforced in sees() (dashboards), tenancy.require_module (the module's routes) and the agent team.
ALTER TABLE org_module_setting ADD COLUMN IF NOT EXISTS access_people jsonb;
ALTER TABLE org_module_setting ADD COLUMN IF NOT EXISTS access_functions jsonb;
-- the order of the module's dashboards in the toggle bar and All dashboards (owner, 20 Nov 2026); NULL = the pack's
ALTER TABLE org_module_setting ADD COLUMN IF NOT EXISTS dashboard_order jsonb;
"""
_ready: set[str] = set()  # the databases whose tables exist (per database: tests and tools switch tenancy.DB)


def _conn() -> psycopg.Connection:
    return psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True, row_factory=dict_row)


def _ensure() -> None:
    if tenancy.DB not in _ready:
        with _conn() as c:
            c.execute(DDL)
        _ready.add(tenancy.DB)


def _audit(c: psycopg.Connection, tenant_id: str, actor: str, action: str, subject: str | None,
           detail: dict[str, Any], reason: str | None) -> None:
    c.execute("INSERT INTO org_admin_audit (tenant_id, actor, action, subject, detail, reason) VALUES (%s,%s,%s,%s,%s,%s)",
              (tenant_id, actor, action, subject, json.dumps(detail), reason))


def function_ids() -> list[str]:
    return [f["id"] for f in D.modules_catalog()["functions"]]


def module_functions() -> dict[str, list[str]]:
    return {m["id"]: list(m.get("functions") or []) for m in D.modules_catalog()["modules"]}


# ----------------------------------------------------------------------------------------------- who sees what


def person_functions(tenant_id: str, uid: str) -> list[str]:
    _ensure()
    with _conn() as c:
        r = c.execute("SELECT functions FROM org_person_function WHERE tenant_id=%s AND user_id=%s", (tenant_id, uid)).fetchone()
    return list(r["functions"]) if r else []


def assignments(tenant_id: str) -> dict[str, dict[str, Any]]:
    _ensure()
    with _conn() as c:
        return {r["dashboard_key"]: r for r in c.execute(
            "SELECT * FROM org_dashboard_assignment WHERE tenant_id=%s", (tenant_id,)).fetchall()}


def audience(key: str, module: str | None, assigned: dict[str, dict[str, Any]], custom: bool = False) -> list[str] | None:
    """The business functions a dashboard is pushed to: the published assignment, else its module's functions
    (curated), else None: everyone (a shared dashboard someone made, not pushed yet)."""
    a = assigned.get(key)
    if a and a["version"] > 0:
        return list(a["published_functions"] or [])
    if custom:
        return None
    return module_functions().get(module or "") or None


def sees(tenant: tenancy.Tenant, uid: str | None, key: str, module: str | None, custom: bool = False,
         cache: dict[str, Any] | None = None) -> bool:
    """Whether this person sees this dashboard: administrators and people without a function see all; others see
    the dashboards pushed to one of their functions."""
    if not uid:
        return True
    cache = cache if cache is not None else {}
    if "admin" not in cache:
        cache["admin"] = tenancy.is_org_admin(uid, tenant.tenant_id)
        cache["mine"] = person_functions(tenant.tenant_id, uid)
        cache["assigned"] = assignments(tenant.tenant_id)
    if cache["admin"]:
        return True
    # a module the administrator limited to named people or functions (Admin → Modules → Access)
    if module and not person_has_module(tenant.tenant_id, uid, module, functions=cache["mine"]):
        return False
    if not cache["mine"]:
        return True
    who = audience(key, module, cache["assigned"], custom)
    return who is None or bool(set(who) & set(cache["mine"]))


# ----------------------------------------------------------------------------------------------- the admin view


def _people(tenant: tenancy.Tenant) -> list[dict[str, Any]]:
    with psycopg.connect(tenancy._dsn(tenancy.DB), row_factory=dict_row) as c:
        ids = [r["user_id"] for r in c.execute("SELECT user_id FROM user_tenant WHERE tenant_id=%s", (tenant.tenant_id,))]
    users: dict[str, dict[str, Any]] = {}
    try:
        import os

        with psycopg.connect(tenancy._dsn(os.environ.get("POSTGRES_DATABASE", "auto_ontology")), row_factory=dict_row) as c:
            for u in c.execute('SELECT id, email, name, role FROM frontend."user" WHERE id = ANY(%s)', (ids,)):
                users[u["id"]] = u
    except Exception:  # noqa: BLE001 — no names: ids only
        pass
    with _conn() as c:
        fn = {r["user_id"]: list(r["functions"]) for r in c.execute(
            "SELECT user_id, functions FROM org_person_function WHERE tenant_id=%s", (tenant.tenant_id,))}
    out = [{"user_id": i, "email": (users.get(i) or {}).get("email"), "name": (users.get(i) or {}).get("name"),
            "admin": tenancy.has_admin_role((users.get(i) or {}).get("role")), "functions": fn.get(i, [])} for i in ids]
    return sorted(out, key=lambda p: (str(p["name"] or p["email"] or p["user_id"]).lower()))


def view(tenant: tenancy.Tenant) -> dict[str, Any]:
    _ensure()
    cat = D.modules_catalog()
    pack = D.pack_for(tenant)
    assigned = assignments(tenant.tenant_id)
    enabled = set(tenant.modules or ())
    dashes = []
    for d in pack["dashboards"]:
        a = assigned.get(d["id"])
        dashes.append({
            "key": d["id"], "title": d["title"], "module": d.get("module"), "kind": "curated",
            "fits_profile": D.applies(d, tenant.profile or {}),
            "module_enabled": not d.get("module") or d["module"] in enabled,
            "functions": audience(d["id"], d.get("module"), assigned) or [],
            "draft": (a or {}).get("draft_functions"), "version": (a or {}).get("version", 0),
            "published_by": (a or {}).get("published_by"), "published_at": (a or {}).get("published_at"),
        })
    from . import custom  # noqa: PLC0415

    with custom._conn(dict_row) as c:
        shared = c.execute("SELECT id, title, owner_id FROM user_dashboard WHERE tenant_id=%s AND shared ORDER BY title",
                           (tenant.tenant_id,)).fetchall()
    names = custom._names([r["owner_id"] for r in shared]) if shared else {}
    for r in shared:
        key = f"mine:{r['id']}"
        a = assigned.get(key)
        dashes.append({
            "key": key, "title": r["title"], "module": None, "kind": "shared",
            "owner": names.get(r["owner_id"]) or "a colleague", "fits_profile": True, "module_enabled": True,
            "functions": audience(key, None, assigned, custom=True) or [],
            "draft": (a or {}).get("draft_functions"), "version": (a or {}).get("version", 0),
            "published_by": (a or {}).get("published_by"), "published_at": (a or {}).get("published_at"),
        })
    with _conn() as c:
        audit = c.execute("SELECT actor, action, subject, detail, reason, at FROM org_admin_audit WHERE tenant_id=%s "
                          "ORDER BY at DESC LIMIT 30", (tenant.tenant_id,)).fetchall()
    people = _people(tenant)
    actors = {p["user_id"]: p["name"] or p["email"] for p in people}
    for a in audit:
        a["actor_name"] = actors.get(a["actor"], "an administrator")
    for d in dashes:
        d["published_by_name"] = actors.get(d.get("published_by") or "", None)
    return {
        "organisation": tenant.display_name,
        "profile": tenant.profile or {},
        "entity_types": list(ENTITY_TYPES),
        "functions": cat["functions"],
        "modules": [{**m, "enabled": m["id"] in enabled,
                     "dashboards": sum(1 for d in pack["dashboards"] if d.get("module") == m["id"])} for m in cat["modules"]],
        "dashboards": dashes,
        "people": people,
        "audit": audit,
    }


# ----------------------------------------------------------------------------------------------- changes


def _admin(request: Request) -> tuple[tenancy.Tenant, str]:
    tenant = tenancy.require(request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    if not tenancy.is_org_admin(uid, tenant.tenant_id):
        raise HTTPException(403, "Only an administrator of your organisation can manage its dashboards.")
    return tenant, uid


def _reason(text: str | None) -> str:
    t = " ".join((text or "").split())
    if len(t) < 5:
        raise HTTPException(422, "Give a reason (at least 5 characters).")
    return t[:500]


class SetupIn(BaseModel):
    modules: list[str] | None = None
    profile: dict[str, Any] | None = None
    reason: str = ""


def set_setup(tenant: tenancy.Tenant, uid: str, body: SetupIn) -> dict[str, Any]:
    reason = _reason(body.reason)
    known = {m["id"] for m in D.modules_catalog()["modules"]}
    modules = None
    if body.modules is not None:
        # an organisation may run with no module switched on (owner decision 13 Nov 2026)
        modules = [m for m in dict.fromkeys(body.modules) if m in known]
    profile = None
    if body.profile is not None:
        p = body.profile
        if p.get("entity_type") not in ENTITY_TYPES:
            raise HTTPException(422, "Choose the type of organisation.")
        fy = int(p.get("fiscal_year_start") or 1)
        if not 1 <= fy <= 12:
            raise HTTPException(422, "The fiscal year starts in a month from 1 to 12.")
        profile = {"entity_type": p["entity_type"], "sector": " ".join(str(p.get("sector") or "").split())[:40],
                   "fiscal_year_start": fy}
    tenancy.set_setup(tenant.tenant_id, uid, modules, profile)
    _ensure()
    with _conn() as c:
        _audit(c, tenant.tenant_id, uid, "setup_changed", None, {"modules": modules, "profile": profile}, reason)
    fresh = tenancy._load(tenant.tenant_id) or tenant
    return view(fresh)


class FunctionsIn(BaseModel):
    functions: list[str] = Field(default_factory=list)


def set_person(tenant: tenancy.Tenant, uid: str, person: str, body: FunctionsIn) -> dict[str, Any]:
    fns = [f for f in dict.fromkeys(body.functions) if f in function_ids()]
    with psycopg.connect(tenancy._dsn(tenancy.DB)) as c:
        if not c.execute("SELECT 1 FROM user_tenant WHERE tenant_id=%s AND user_id=%s", (tenant.tenant_id, person)).fetchone():
            raise HTTPException(404, "This person does not work for your organisation.")
    _ensure()
    with _conn() as c:
        c.execute("INSERT INTO org_person_function (tenant_id, user_id, functions, updated_by) VALUES (%s,%s,%s,%s) "
                  "ON CONFLICT (tenant_id, user_id) DO UPDATE SET functions=EXCLUDED.functions, "
                  "updated_by=EXCLUDED.updated_by, updated_at=now()", (tenant.tenant_id, person, json.dumps(fns), uid))
        _audit(c, tenant.tenant_id, uid, "person_functions", person, {"functions": fns}, None)
    return view(tenant)


def _known_key(tenant: tenancy.Tenant, key: str) -> None:
    if key.startswith("mine:") and key[5:].isdigit():
        from . import custom  # noqa: PLC0415

        with custom._conn(dict_row) as c:
            if not c.execute("SELECT 1 FROM user_dashboard WHERE tenant_id=%s AND id=%s AND shared",
                             (tenant.tenant_id, int(key[5:]))).fetchone():
                raise HTTPException(404, "Only a dashboard shared with the organisation can be pushed.")
        return
    if key not in {d["id"] for d in D.pack_for(tenant)["dashboards"]}:
        raise HTTPException(404, "No such dashboard.")


def set_draft(tenant: tenancy.Tenant, uid: str, key: str, body: FunctionsIn) -> dict[str, Any]:
    _known_key(tenant, key)
    fns = [f for f in dict.fromkeys(body.functions) if f in function_ids()]
    _ensure()
    with _conn() as c:
        c.execute("INSERT INTO org_dashboard_assignment (tenant_id, dashboard_key, draft_functions, draft_by, draft_at) "
                  "VALUES (%s,%s,%s,%s,now()) ON CONFLICT (tenant_id, dashboard_key) DO UPDATE SET "
                  "draft_functions=EXCLUDED.draft_functions, draft_by=EXCLUDED.draft_by, draft_at=now()",
                  (tenant.tenant_id, key, json.dumps(fns), uid))
    return view(tenant)


class PublishIn(BaseModel):
    reason: str = ""


def publish(tenant: tenancy.Tenant, uid: str, key: str, body: PublishIn) -> dict[str, Any]:
    """Push the drafted assignment to the people of those functions, as a new version (admin approval)."""
    reason = _reason(body.reason)
    _known_key(tenant, key)
    _ensure()
    with _conn() as c:
        a = c.execute("SELECT * FROM org_dashboard_assignment WHERE tenant_id=%s AND dashboard_key=%s",
                      (tenant.tenant_id, key)).fetchone()
        if not a or a["draft_functions"] is None:
            raise HTTPException(409, "There is no change to publish: choose the functions first.")
        fns = list(a["draft_functions"])
        c.execute("UPDATE org_dashboard_assignment SET published_functions=draft_functions, draft_functions=NULL, "
                  "version=version+1, published_by=%s, published_at=now() WHERE tenant_id=%s AND dashboard_key=%s",
                  (uid, tenant.tenant_id, key))
        _audit(c, tenant.tenant_id, uid, "dashboard_published", key, {"functions": fns, "version": a["version"] + 1}, reason)
    return view(tenant)


# ----------------------------------------------------------------------------------------------- API


@router.get("/packs/admin")
async def admin_view(request: Request) -> dict[str, Any]:
    """Administrators: the organisation's modules, profile, dashboards with the functions they are pushed to, its
    people with their functions, and the audit trail."""
    tenant, _ = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(view, tenant)


@router.put("/packs/admin/setup")
async def admin_setup(body: SetupIn, request: Request) -> dict[str, Any]:
    """Administrators: the modules the organisation uses and/or its profile, with a reason."""
    tenant, uid = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(set_setup, tenant, uid, body)


@router.put("/packs/admin/people/{person}")
async def admin_person(person: str, body: FunctionsIn, request: Request) -> dict[str, Any]:
    """Administrators: the business functions a person works in."""
    tenant, uid = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(set_person, tenant, uid, person, body)


@router.put("/packs/admin/dashboards/{key}")
async def admin_draft(key: str, body: FunctionsIn, request: Request) -> dict[str, Any]:
    """Administrators: draft which functions a dashboard is pushed to (not visible until published)."""
    tenant, uid = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(set_draft, tenant, uid, key, body)


@router.post("/packs/admin/dashboards/{key}/publish")
async def admin_publish(key: str, body: PublishIn, request: Request) -> dict[str, Any]:
    """Administrators: publish the drafted assignment with a reason; the people of those functions see it."""
    tenant, uid = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(publish, tenant, uid, key, body)


# ----------------------------------------------------------------------------------------------- console: usage and feedback


def _q(dbname: str, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    try:
        with psycopg.connect(tenancy._dsn(dbname), row_factory=dict_row) as c:
            return c.execute(sql, params).fetchall()
    except Exception:  # noqa: BLE001 — a source that is not there yet counts as empty
        return []


def _app_db() -> str:
    import os

    return os.environ.get("POSTGRES_DATABASE", "auto_ontology")


def _store_db() -> str:
    from auto_ontology.server.ecl_dashboard import store  # noqa: PLC0415

    return getattr(store, "DB", None) or "ecl_narrator"


def overview(tenant: tenancy.Tenant) -> dict[str, Any]:
    """The organisation's use of the platform: people, activity, questions, feedback and what is set up. Counts of
    rows, nothing estimated."""
    people = _people(tenant)
    ids = [p["user_id"] for p in people]
    active = _q(_app_db(), 'SELECT count(DISTINCT "userId") AS n FROM frontend.session WHERE "userId" = ANY(%s) '
                "AND \"updatedAt\" > now() - interval '7 days'", (ids,))
    per_day = _q(_app_db(), "SELECT date_trunc('day', question_timestamp)::date AS day, count(*) AS n "
                            "FROM frontend.conversation_analytics WHERE user_id = ANY(%s) "
                            "AND question_timestamp > now() - interval '14 days' GROUP BY 1 ORDER BY 1", (ids,))
    total_q = _q(_app_db(), "SELECT count(*) AS n FROM frontend.conversation_analytics WHERE user_id = ANY(%s)", (ids,))
    ratings = _q(_store_db(), "SELECT count(*) FILTER (WHERE thumb = 'up') AS up, count(*) FILTER (WHERE thumb = 'down') AS down, "
                              "count(*) FILTER (WHERE coalesce(comment, '') <> '') AS comments FROM answer_rating WHERE tenant_id=%s",
                 (tenant.tenant_id,))
    tasks = _q(_store_db(), "SELECT count(*) AS n FROM agent_task WHERE tenant_id=%s", (tenant.tenant_id,))
    schedules = _q(_store_db(), "SELECT count(*) AS n FROM automation_schedule WHERE tenant_id=%s", (tenant.tenant_id,))
    customs = _q(tenancy.DB, "SELECT count(*) AS n, count(*) FILTER (WHERE shared) AS shared FROM user_dashboard WHERE tenant_id=%s",
                 (tenant.tenant_id,))
    analyses = _q(tenancy.DB, "SELECT count(*) AS n FROM pack_tile_insight WHERE tenant_id=%s", (tenant.tenant_id,))
    reports = _q(tenancy.DB, "SELECT count(*) AS n FROM pack_report_file WHERE tenant_id=%s", (tenant.tenant_id,))
    models = _q(tenancy.DB, "SELECT status, count(*) AS n FROM pi_model_version WHERE tenant_id=%s GROUP BY 1", (tenant.tenant_id,))
    pack = D.pack_for(tenant)
    first = lambda rows, k="n": int((rows[0] if rows else {}).get(k) or 0)  # noqa: E731
    days = {str(r["day"]): int(r["n"]) for r in per_day}
    from datetime import date, timedelta  # noqa: PLC0415

    series = [{"day": (date.today() - timedelta(days=13 - i)).isoformat(),
               "n": days.get((date.today() - timedelta(days=13 - i)).isoformat(), 0)} for i in range(14)]
    return {
        "organisation": tenant.display_name,
        "people": len(people), "admins": sum(1 for p in people if p["admin"]),
        "without_function": sum(1 for p in people if not p["admin"] and not p["functions"]),
        "active_7d": first(active),
        "questions_total": first(total_q), "questions_14d": series,
        "ratings": {"up": first(ratings, "up"), "down": first(ratings, "down"), "comments": first(ratings, "comments")},
        "tasks": first(tasks), "schedules": first(schedules),
        "dashboards": len(D.visible_dashboards(tenant, pack)), "own_dashboards": first(customs), "shared_dashboards": first(customs, "shared"),
        "tile_analyses": first(analyses), "reports": first(reports),
        "models": {r["status"]: int(r["n"]) for r in models},
        # the same counts the pages show (screen audit 20 Nov 2026: "Modules 1" while Modules lists 9): switched on,
        # of the catalogue's modules
        "modules": len(tenant.modules or ()),
        "modules_total": len(_catalogue_modules()),
        # AI health, from ai_agent_run (the same rows as Admin → AI governance → Run log): runs, failures, cost
        "ai": _ai_health(tenant.tenant_id),
    }


def _catalogue_modules() -> list[dict[str, Any]]:
    try:
        from modules._platform import catalogue as product  # noqa: PLC0415

        return list(product.catalogue()["modules"])
    except Exception:  # noqa: BLE001
        return []


def _ai_health(tenant_id: str) -> dict[str, Any]:
    try:
        from auto_ontology.server import agents_registry as reg  # noqa: PLC0415

        stats = reg.STORE.stats(tenant_id)
        return {**reg.usage(list(stats.values())),
                "unregistered_30d": int((stats.get(reg.UNREGISTERED) or {}).get("runs") or 0)}
    except Exception:  # noqa: BLE001 — the overview shows the rest
        return {}


def feedback(tenant: tenancy.Tenant, thumb: str | None = None) -> dict[str, Any]:
    """What people said about the chat's answers: thumbs, scores and comments, newest first."""
    rows = _q(_store_db(), "SELECT message_id, user_id, thumb, scores, comment, question, left(answer_text, 600) AS answer, updated_at "
                           "FROM answer_rating WHERE tenant_id=%s AND (%s::text IS NULL OR thumb=%s) ORDER BY updated_at DESC LIMIT 200",
              (tenant.tenant_id, thumb, thumb))
    names = {p["user_id"]: p["name"] or p["email"] for p in _people(tenant)}
    # the administrator's triage of each answer (AI governance: wrong / hallucination / dismissed / fixed)
    try:
        from auto_ontology.server.ai_governance import hub  # noqa: PLC0415

        triage = hub.triage_all(tenant.tenant_id)
    except Exception:  # noqa: BLE001 — the feedback lists without its triage
        triage = {}
    for r in rows:
        r["who"] = names.get(r["user_id"], "a colleague")
        t = triage.get(r["message_id"])
        r["triage"] = {"status": t["status"], "note": t["note"]} if t else None
    return {"items": rows}


@router.get("/packs/admin/overview")
async def admin_overview(request: Request) -> dict[str, Any]:
    """Administrators: how the organisation uses the platform (counts of rows only)."""
    tenant, _ = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(overview, tenant)


@router.get("/packs/admin/feedback")
async def admin_feedback(request: Request, thumb: str | None = None) -> dict[str, Any]:
    """Administrators: the feedback people gave on the chat's answers."""
    tenant, _ = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(feedback, tenant, thumb if thumb in ("up", "down") else None)


# ----------------------------------------------------------------------------------------------- modules: on/off and settings


_mod_cache: dict[str, tuple[float, dict[str, dict[str, Any]]]] = {}


def module_features(module_id: str) -> list[dict[str, Any]]:
    """A module's features (module.yaml ``features``: feature code, name, dashboards, agent); [] for a module without."""
    try:
        from modules._platform import registry  # noqa: PLC0415

        m = registry.get(module_id)
        return list((m.manifest.get("features") if m else None) or [])
    except Exception:  # noqa: BLE001
        return []


def features_off(tenant_id: str, module_id: str) -> set[str]:
    """The module's features the organisation switched off (feature codes)."""
    try:
        return set((module_settings(tenant_id).get(module_id) or {}).get("features_off") or [])
    except Exception:  # noqa: BLE001 — a setting that cannot be read switches nothing off
        return set()


def dashboards_off(tenant_id: str) -> set[str]:
    """Every dashboard of a feature the organisation switched off, across its modules."""
    out: set[str] = set()
    for mid, row in (module_settings(tenant_id) or {}).items():
        off = set(row.get("features_off") or [])
        for f in module_features(mid) if off else []:
            if str(f.get("code")) in off:
                out |= {str(d) for d in f.get("dashboards") or []}
    return out


def agents_off(tenant_id: str) -> set[str]:
    """The agent of every feature the organisation switched off (team member ids)."""
    out: set[str] = set()
    for mid, row in (module_settings(tenant_id) or {}).items():
        off = set(row.get("features_off") or [])
        out |= {str(f["agent"]) for f in module_features(mid) if off and str(f.get("code")) in off and f.get("agent")}
    return out


def module_access(tenant_id: str, module_id: str) -> tuple[list[str], list[str]]:
    """Who was granted the module: (people, functions). Nobody named = nobody but the CFO and the organisation's
    administrators (deny-default, B-04, owner decision 26 Nov 2026)."""
    row = (module_settings(tenant_id) or {}).get(module_id) or {}
    return list(row.get("access_people") or []), list(row.get("access_functions") or [])


def _is_cfo(tenant_id: str, uid: str) -> bool:
    from auto_ontology.server.work import permissions as work_perms  # noqa: PLC0415 — work imports packs lazily too

    try:
        return "cfo" in work_perms.roles_of(tenant_id, uid)
    except Exception:  # noqa: BLE001 — a role that cannot be read is no exception
        return False


def person_has_module(tenant_id: str, uid: str | None, module_id: str, functions: list[str] | None = None) -> bool:
    """Whether this person may use the module (B-04, deny-default): a person granted it by name, a person of a
    business function granted it, the CFO (the Work role ``cfo``) or an administrator of the organisation. Nobody
    else, also not when nobody was granted it. It says nothing about whether the organisation has the module switched
    on (``tenant.has_module``) and grants no data scope, approval or segregation-of-duties exception. Read on every
    request (the settings cache is cleared on save), so a change applies at the next request. Fails closed."""
    if not uid:
        return False
    try:
        people, fns = module_access(tenant_id, module_id)
    except Exception:  # noqa: BLE001 — grants that cannot be read: no access, except to the exceptions below
        people, fns = [], []
    if uid in people:
        return True
    mine = functions if functions is not None else person_functions(tenant_id, uid)
    if set(mine) & set(fns):
        return True
    return tenancy.is_org_admin(uid, tenant_id) or _is_cfo(tenant_id, uid)


def modules_denied(tenant_id: str, uid: str | None) -> set[str]:
    """The enabled modules of this organisation this person may not use (their agents are not called for them)."""
    t = next((x for x in tenancy.all_tenants() if x.tenant_id == tenant_id), None)
    enabled = list((t.modules if t else None) or ())
    if not uid:
        return set(enabled)
    try:
        mine = person_functions(tenant_id, uid)
    except Exception:  # noqa: BLE001
        mine = []
    return {m for m in enabled if not person_has_module(tenant_id, uid, m, functions=mine)}


def grant_current_members(tenant_id: str, actor: str, reason: str, *, dry_run: bool = False) -> list[dict[str, Any]]:
    """The B-04 transition: every enabled module nobody was granted yet (it was open to the whole organisation) is
    granted by name to each person who is a member today, so nobody loses access when deny-default starts. Run once,
    before the switch; a module with any grant is left as it is, and a person who joins later gets no grant. Audited
    per module as ``module_access_migrated``."""
    t = next((x for x in tenancy.all_tenants() if x.tenant_id == tenant_id), None)
    if t is None:
        return []
    _ensure()
    members = sorted(tenancy.people_of(tenant_id))
    cfg = module_settings(tenant_id) or {}
    done: list[dict[str, Any]] = []
    for m in t.modules or ():
        row = cfg.get(m) or {}
        if row.get("access_people") is not None or row.get("access_functions") is not None:
            continue
        done.append({"module_id": m, "people": members})
        if dry_run:
            continue
        with _conn() as c:
            c.execute("INSERT INTO org_module_setting (tenant_id, module_id, access_people, access_functions, updated_by) "
                      "VALUES (%s,%s,%s,'[]'::jsonb,%s) ON CONFLICT (tenant_id, module_id) DO UPDATE SET "
                      "access_people=EXCLUDED.access_people, access_functions=EXCLUDED.access_functions, "
                      "updated_by=EXCLUDED.updated_by, updated_at=now() "
                      "WHERE org_module_setting.access_people IS NULL AND org_module_setting.access_functions IS NULL",
                      (tenant_id, m, json.dumps(members), actor))
            _audit(c, tenant_id, actor, "module_access_migrated", m, {"people": members, "functions": []}, reason)
    _mod_cache.pop(tenant_id, None)
    return done


def module_settings(tenant_id: str) -> dict[str, dict[str, Any]]:
    """The organisation's module settings (cached briefly; a change clears it)."""
    import time

    hit = _mod_cache.get(tenant_id)
    if hit and time.time() - hit[0] < 30:
        return hit[1]
    _ensure()
    with _conn() as c:
        out = {r["module_id"]: r for r in c.execute("SELECT * FROM org_module_setting WHERE tenant_id=%s", (tenant_id,)).fetchall()}
    _mod_cache[tenant_id] = (time.time(), out)
    return out


def _pack_or_empty(tenant: tenancy.Tenant) -> dict[str, Any]:
    """The organisation's SQL pack, or an empty one when it has none (an organisation that only uses a module with
    its own stateful screens, such as Budgeting & FP&A)."""
    try:
        return D.pack_for(tenant)
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
        return {"dashboards": [], "thresholds": {}}


def _stateful(module_id: str) -> dict[str, Any] | None:
    """A module whose dashboards are its own screens (``screens: stateful``): its manifest, else None."""
    try:
        from modules._platform import registry  # noqa: PLC0415

        m = registry.get(module_id)
    except ImportError:
        return None
    return m.manifest if m and m.manifest.get("screens") == "stateful" else None


def _stateful_dashboards(tenant: tenancy.Tenant, module_id: str, man: dict[str, Any]) -> list[dict[str, Any]]:
    """A stateful module's dashboards for this organisation — only when it has bound its data (else: needs setup):
    the SQL dashboards of the contract parts its binding provides, and the code-computed dashboards when it provides
    their part (``provider_part``) and they are switched on. The ids are the ones the dashboard engine serves, so a
    saved default list hides nothing it should show (they were the manifest's underscore ids before, 20 Nov 2026)."""
    from modules._platform import registry  # noqa: PLC0415

    mod = registry.get(module_id)
    if not mod or not mod.binding(tenant.tenant_id):
        return []
    try:
        bound = mod.parts_of(tenant.tenant_id)
    except Exception:  # noqa: BLE001 — a binding that names an unknown part offers nothing
        return []
    out = [{"id": d["id"], "title": d.get("title", d["id"]), "module": module_id}
           for d in mod.dashboards() if str(d.get("part") or mod.main_part) in bound]
    prov = man.get("provider")
    if prov and (not man.get("provider_part") or man["provider_part"] in bound):
        from auto_ontology.server.fpa import legacy  # noqa: PLC0415

        if module_id != legacy.MODULE or legacy.ui_enabled():
            out += [{"id": d["id"], "title": d["title"], "module": module_id}
                    for d in getattr(D.provider(prov), "DASHBOARDS", [])]
    order = [str(x) for x in man.get("dashboards") or []]
    norm = lambda i: i.replace("-", "_")  # noqa: E731 — the manifest lists the provider's ids with underscores
    return sorted(out, key=lambda d: order.index(norm(d["id"])) if norm(d["id"]) in order else
                  (order.index(d["id"]) if d["id"] in order else len(order)))


def settings_meta(pack: dict[str, Any], man: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Each module setting's unit, bounds and label. A stateful module declares its settings in its manifest
    (``settings:`` with label/default/min/max) as percentages (5 = 5 %), or as an amount in the reporting currency's
    millions (``unit: amount``, e.g. an absolute materiality of USD 5 m); a SQL pack's thresholds are shares
    (0.08 = 8 %). The Admin screen shows a percentage or a share in %, an amount as it is, and a save is checked
    against these bounds."""
    if man is not None:
        return {k: {"unit": "amount" if v.get("unit") == "amount" else "percent", "label": v.get("label"), "min": float(v.get("min", 0)),
                    "max": float(v.get("max", 100))} for k, v in (man.get("settings") or {}).items()}
    return {k: {"unit": "share", "label": None, "min": 0.0, "max": 1.0} for k in (pack.get("thresholds") or {})}


def check_settings(values: dict[str, Any], meta: dict[str, dict[str, Any]]) -> dict[str, float]:
    """The known settings of a save, each a finite number within its bounds (a percentage 0–100, a share 0–1);
    anything else is refused (422) rather than stored."""
    out: dict[str, float] = {}
    for k, v in values.items():
        if k not in meta:
            continue
        try:
            x = float(v)
        except (TypeError, ValueError):
            raise HTTPException(422, f"{meta[k].get('label') or k}: not a number.") from None
        lo, hi = meta[k]["min"], meta[k]["max"]
        if not math.isfinite(x) or x < lo or x > hi:
            if meta[k]["unit"] == "amount":
                raise HTTPException(422, f"{meta[k].get('label') or k}: must be between {lo:g} and {hi:g}.")
            scale = 1.0 if meta[k]["unit"] == "percent" else 100.0
            raise HTTPException(422, f"{meta[k].get('label') or k}: must be between {lo * scale:g} % and {hi * scale:g} %.")
        out[k] = x
    return out


def modules_view(tenant: tenancy.Tenant) -> dict[str, Any]:
    """Every module of the platform: whether the organisation uses it, its dashboards in the organisation's pack (which
    are on by default, the start one), its default period and its settings (thresholds)."""
    cat = D.modules_catalog()
    pack = _pack_or_empty(tenant)
    cfg = module_settings(tenant.tenant_id)
    enabled = set(tenant.modules or ())
    fnl = {f["id"]: f["label"] for f in cat["functions"]}
    out = []
    for m in cat["modules"]:
        man = _stateful(m["id"])
        if man is not None:
            c = cfg.get(m["id"]) or {}
            dashes = D.apply_order(_stateful_dashboards(tenant, m["id"], man), {m["id"]: c})
            on = c.get("default_dashboards")
            out.append({
                **m, "enabled": m["id"] in enabled, "function_labels": [fnl.get(f, f) for f in m.get("functions", [])],
                "dashboards": [{"id": d["id"], "title": d["title"], "fits_profile": True,
                                "default": on is None or d["id"] in on} for d in dashes],
                "start_dashboard": c.get("start_dashboard"), "default_period": c.get("default_period"),
                "settings": {**{k: float(v.get("default", 0)) for k, v in (man.get("settings") or {}).items()},
                             **(c.get("settings") or {})} if dashes else {},
                "settings_meta": settings_meta(pack, man) if dashes else {},
                "available": bool(dashes), "stateful": True,
                "needs_setup": None if dashes else "No data binding for this organisation yet: map its warehouse "
                                                   "onto the module's data contract first.",
            })
            continue
        c = cfg.get(m["id"]) or {}
        dashes = D.apply_order([d for d in pack["dashboards"] if d.get("module") == m["id"]], {m["id"]: c})
        on = c.get("default_dashboards")
        out.append({
            **m, "enabled": m["id"] in enabled, "function_labels": [fnl.get(f, f) for f in m.get("functions", [])],
            "dashboards": [{"id": d["id"], "title": d["title"], "fits_profile": D.applies(d, tenant.profile or {}),
                            "default": on is None or d["id"] in on} for d in dashes],
            "start_dashboard": c.get("start_dashboard"),
            "default_period": c.get("default_period"),
            "settings": {**{k: float(v) for k, v in (pack.get("thresholds") or {}).items()}, **(c.get("settings") or {})}
            if dashes else {},
            "settings_meta": settings_meta(pack, None) if dashes else {},
            "available": bool(dashes),
        })
    # the features of a module package, each with its dashboards, its agent and whether it is on (owner, 20 Nov 2026)
    people = [{"user_id": p["user_id"], "name": tenancy.display_name(p["name"], p["email"]), "admin": p["admin"]}
              for p in _people(tenant)]
    run_stats: dict[str, dict[str, Any]] | None = None
    for m in out:
        ap, af = module_access(tenant.tenant_id, m["id"])
        members = {p["user_id"] for p in people}
        m["access"] = {"everyone": bool(members) and members <= set(ap), "people": ap, "functions": af}
        # the module's agents from the one registry the Agent Store reads too, with runs, tokens and cost
        if m.get("status") != "deprecated":
            try:
                from auto_ontology.server import agents_registry as reg  # noqa: PLC0415

                if run_stats is None:
                    run_stats = reg.STORE.stats(tenant.tenant_id)
                m["roster"] = reg.module_roster(tenant, m["id"], run_stats)
            except Exception:  # noqa: BLE001 — the card shows its settings without the agent list
                m["roster"] = None
        off = features_off(tenant.tenant_id, m["id"])
        m["features"] = [{"code": str(f.get("code")), "name": f.get("name"), "dashboards": list(f.get("dashboards") or []),
                          "agent": f.get("agent"), "on": str(f.get("code")) not in off} for f in module_features(m["id"])]
    return {"organisation": tenant.display_name, "periods": D.pack_periods(pack), "pack_default_period": D.default_period(pack),
            "modules": out, "product": cat.get("product"), "people": people, "functions": cat["functions"]}


class ModuleIn(BaseModel):
    enabled: bool | None = None
    # the module's features (feature codes, module.yaml ``features``) switched off for the organisation
    features_off: list[str] | None = None
    default_dashboards: list[str] | None = None
    start_dashboard: str | None = None
    default_period: str | None = None
    settings: dict[str, float] | None = None
    # who may use the module (B-04, deny-default): ``access_open`` grants it by name to every person who is a member
    # now (a later member gets no grant); or name people and/or business functions; naming nobody leaves it to the
    # CFO and the administrators
    # the order of the module's dashboards (ids) in the toggle bar and All dashboards
    dashboard_order: list[str] | None = None
    access_open: bool | None = None
    access_people: list[str] | None = None
    access_functions: list[str] | None = None
    reason: str = ""


def set_module(tenant: tenancy.Tenant, uid: str, module_id: str, body: ModuleIn) -> dict[str, Any]:
    """An administrator switches a module on or off and sets its defaults, with a reason."""
    reason = _reason(body.reason)
    cat = {m["id"]: m for m in D.modules_catalog()["modules"]}
    if module_id not in cat:
        raise HTTPException(404, "No such module.")
    pack = _pack_or_empty(tenant)
    own = [d["id"] for d in pack["dashboards"] if d.get("module") == module_id]
    man = _stateful(module_id)
    meta = settings_meta(pack, man)
    if man is not None:
        own = [d["id"] for d in _stateful_dashboards(tenant, module_id, man)]
        pack = {**pack, "thresholds": {k: v.get("default", 0) for k, v in (man.get("settings") or {}).items()},
                "periods": man.get("periods") or pack.get("periods")}
    if body.enabled is not None:
        mods = [m for m in (tenant.modules or ()) if m != module_id] + ([module_id] if body.enabled else [])
        if body.enabled and not own:
            raise HTTPException(409, "This module has no dashboards set up for your organisation yet.")
        tenancy.set_setup(tenant.tenant_id, uid, mods, None)
    detail: dict[str, Any] = {"enabled": body.enabled}
    if body.features_off is not None:
        known = {str(f.get("code")) for f in module_features(module_id)}
        off = [f for f in dict.fromkeys(body.features_off) if f in known]
        if body.features_off and not off:
            raise HTTPException(422, "Unknown feature.")
        with _conn() as c:
            c.execute("INSERT INTO org_module_setting (tenant_id, module_id, features_off, updated_by) VALUES (%s,%s,%s,%s) "
                      "ON CONFLICT (tenant_id, module_id) DO UPDATE SET features_off=EXCLUDED.features_off, "
                      "updated_by=EXCLUDED.updated_by, updated_at=now()",
                      (tenant.tenant_id, module_id, json.dumps(off), uid))
        _mod_cache.pop(tenant.tenant_id, None)
        detail["features_off"] = off
    if body.dashboard_order is not None:
        order = [d for d in dict.fromkeys(body.dashboard_order) if d in own]
        if len(order) != len(set(body.dashboard_order)):
            raise HTTPException(422, "Unknown dashboard in the order.")
        with _conn() as c:
            c.execute("INSERT INTO org_module_setting (tenant_id, module_id, dashboard_order, updated_by) VALUES (%s,%s,%s,%s) "
                      "ON CONFLICT (tenant_id, module_id) DO UPDATE SET dashboard_order=EXCLUDED.dashboard_order, "
                      "updated_by=EXCLUDED.updated_by, updated_at=now()",
                      (tenant.tenant_id, module_id, json.dumps(order), uid))
        _mod_cache.pop(tenant.tenant_id, None)
        detail["dashboard_order"] = order
    if body.access_open or body.access_people is not None or body.access_functions is not None:
        if body.access_open:
            people, fns = sorted(m["user_id"] for m in _people(tenant)), []
        else:
            members = {p["user_id"] for p in _people(tenant)}
            people = [p for p in dict.fromkeys(body.access_people or []) if p in members]
            known_fns = set(function_ids())
            fns = [f for f in dict.fromkeys(body.access_functions or []) if f in known_fns]
            if len(people) != len(set(body.access_people or [])) or len(fns) != len(set(body.access_functions or [])):
                raise HTTPException(422, "Unknown person or business function.")
        with _conn() as c:
            c.execute("INSERT INTO org_module_setting (tenant_id, module_id, access_people, access_functions, updated_by) "
                      "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (tenant_id, module_id) DO UPDATE SET "
                      "access_people=EXCLUDED.access_people, access_functions=EXCLUDED.access_functions, "
                      "updated_by=EXCLUDED.updated_by, updated_at=now()",
                      (tenant.tenant_id, module_id, json.dumps(people), json.dumps(fns), uid))
        _mod_cache.pop(tenant.tenant_id, None)
        detail["access"] = {"people": people, "functions": fns, "everyone_now": bool(body.access_open)}
    if any(v is not None for v in (body.default_dashboards, body.start_dashboard, body.default_period, body.settings)):
        cur = module_settings(tenant.tenant_id).get(module_id) or {}
        dd = cur.get("default_dashboards")
        if body.default_dashboards is not None:
            dd = [d for d in body.default_dashboards if d in own]
            if not dd:
                raise HTTPException(422, "Keep at least one dashboard of this module on.")
        start = body.start_dashboard if body.start_dashboard is not None else cur.get("start_dashboard")
        if start and start not in (dd or own):
            start = None
        period = body.default_period if body.default_period is not None else cur.get("default_period")
        if period and period not in {p["value"] for p in D.pack_periods(pack)}:
            raise HTTPException(422, "Unknown period.")
        settings = dict(cur.get("settings") or {})
        if body.settings is not None:
            settings = check_settings(body.settings, meta)
        with _conn() as c:
            c.execute("INSERT INTO org_module_setting (tenant_id, module_id, default_dashboards, start_dashboard, default_period, settings, updated_by) "
                      "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (tenant_id, module_id) DO UPDATE SET default_dashboards=EXCLUDED.default_dashboards, "
                      "start_dashboard=EXCLUDED.start_dashboard, default_period=EXCLUDED.default_period, settings=EXCLUDED.settings, "
                      "updated_by=EXCLUDED.updated_by, updated_at=now()",
                      (tenant.tenant_id, module_id, json.dumps(dd) if dd is not None else None, start, period, json.dumps(settings), uid))
        _mod_cache.pop(tenant.tenant_id, None)
        detail.update({"default_dashboards": dd, "start_dashboard": start, "default_period": period, "settings": settings})
    _ensure()
    with _conn() as c:
        _audit(c, tenant.tenant_id, uid, "module_changed", module_id, detail, reason)
    return modules_view(tenancy._load(tenant.tenant_id) or tenant)


@router.get("/packs/admin/modules")
async def admin_modules(request: Request) -> dict[str, Any]:
    """Administrators: every module, whether the organisation uses it, and its defaults."""
    tenant, _ = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(modules_view, tenant)


@router.put("/packs/admin/modules/{module_id}")
async def admin_module(module_id: str, body: ModuleIn, request: Request) -> dict[str, Any]:
    """Administrators: switch a module on or off, or set its default dashboards, start dashboard, period and
    thresholds — with a reason."""
    tenant, uid = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(set_module, tenant, uid, module_id, body)
