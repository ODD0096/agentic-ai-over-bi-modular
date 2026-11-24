"""Canvas, Pages and Spaces: save chat answers to a page, write and comment on it together, ask the agent.

- A **space** holds pages and has members (owner | editor | viewer). Everyone has a personal space,
  "My canvas", made on first use; it is never shared — a page is added to a shared space to work on
  it with colleagues.
- A **page** is one Yjs document, edited live through the collab server (`collab/`), which keeps its
  state in `page.ydoc` and writes the TipTap JSON (`page.snapshot`) and plain text (`page.text`) on
  every store. Saved chat answers are `eclAnswer` nodes (see frontend/lib/canvas/answer.ts).
- **Comments** are threads anchored to highlighted text (a comment mark with `mark_id` in the page),
  with replies, @mentions of people and the agent, and Resolve / Reopen. When the agent changes the
  page from a thread, the change is recorded on its reply so it can be undone.
- **The agent** (the reader's one agent: its name, look, voice and skills from `personal`) rewrites a
  selection, answers in a thread, or writes new blocks into the page. Every figure it writes must come
  from the page, the selection or the saved answers' rows; otherwise it is asked again (at most 3 times).

Identity comes from the private Next.js hop (`x-auto-ontology-user-id`); membership is checked on
every read and write.

Every organisation has the canvas, each on its own: a space belongs to the organisation of the person who made it
(`space.tenant_id`; its pages and comments carry the same id, set by the database from their space), a person
sees and changes only spaces of their own organisation, shares only with colleagues there, and the agent writes
with that organisation's own headline figures (workspace.facts_text) in its own words (workspace.brief). Another
organisation's space, page or comment id answers 404.
"""

from __future__ import annotations

import json
import re
import threading
from typing import Any, Literal

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from langchain_core.messages import HumanMessage, SystemMessage
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output

from auto_ontology.server import tenancy, workspace

from . import personal, store

router = APIRouter()
_lock = threading.Lock()
_ready = False

ROLES = ("owner", "editor", "viewer")
RANK = {"viewer": 1, "editor": 2, "owner": 3}
PERSONAL_NAME = "My canvas"


# ---------------------------------------------------------------- storage


def _ensure() -> None:
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        store._ensure()
        store._q("""
            CREATE TABLE IF NOT EXISTS space (
                id bigserial PRIMARY KEY,
                name text NOT NULL,
                icon text NOT NULL DEFAULT '',
                personal_owner text,
                created_by text NOT NULL,
                created_at timestamptz NOT NULL DEFAULT now(),
                updated_at timestamptz NOT NULL DEFAULT now()
            );
            CREATE UNIQUE INDEX IF NOT EXISTS space_personal ON space (personal_owner) WHERE personal_owner IS NOT NULL;
            CREATE TABLE IF NOT EXISTS space_member (
                space_id bigint NOT NULL REFERENCES space(id) ON DELETE CASCADE,
                user_id text NOT NULL,
                role text NOT NULL CHECK (role IN ('owner', 'editor', 'viewer')),
                added_by text NOT NULL DEFAULT '',
                added_at timestamptz NOT NULL DEFAULT now(),
                PRIMARY KEY (space_id, user_id)
            );
            CREATE INDEX IF NOT EXISTS space_member_user ON space_member (user_id);
            CREATE TABLE IF NOT EXISTS page (
                id bigserial PRIMARY KEY,
                space_id bigint NOT NULL REFERENCES space(id) ON DELETE CASCADE,
                title text NOT NULL DEFAULT 'Untitled',
                ydoc bytea,
                snapshot jsonb,
                text text NOT NULL DEFAULT '',
                created_by text NOT NULL,
                updated_by text,
                created_at timestamptz NOT NULL DEFAULT now(),
                updated_at timestamptz NOT NULL DEFAULT now()
            );
            CREATE INDEX IF NOT EXISTS page_space ON page (space_id, updated_at DESC);
            CREATE TABLE IF NOT EXISTS page_comment (
                id bigserial PRIMARY KEY,
                page_id bigint NOT NULL REFERENCES page(id) ON DELETE CASCADE,
                thread_id bigint,
                mark_id text NOT NULL DEFAULT '',
                anchor_text text NOT NULL DEFAULT '',
                author_kind text NOT NULL DEFAULT 'user',
                author_id text NOT NULL DEFAULT '',
                author_name text NOT NULL DEFAULT '',
                body text NOT NULL,
                mentions jsonb NOT NULL DEFAULT '[]',
                status text NOT NULL DEFAULT 'open',
                action jsonb,
                created_at timestamptz NOT NULL DEFAULT now(),
                updated_at timestamptz NOT NULL DEFAULT now()
            );
            CREATE INDEX IF NOT EXISTS page_comment_page ON page_comment (page_id, thread_id, created_at);
        """)
        _tenant_columns()
        _ready = True


def _tenant_columns() -> None:
    """Spaces, pages and comments carry their organisation. Spaces written before 8 Nov 2026 get their maker's
    organisation; a page and a comment always take the one of their space (a trigger, so pages other modules write
    are scoped too). A personal space is personal per organisation."""
    with psycopg.connect(store._dsn("ecl_narrator"), row_factory=dict_row, autocommit=True) as conn:
        workspace.add_tenant_column(conn, "space", "created_by")
        conn.execute("ALTER TABLE space ALTER COLUMN tenant_id SET NOT NULL")
        conn.execute("DROP INDEX IF EXISTS space_personal")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS space_personal_tenant ON space (tenant_id, personal_owner) "
                     "WHERE personal_owner IS NOT NULL")
        conn.execute("CREATE INDEX IF NOT EXISTS space_tenant ON space (tenant_id)")
        for table in ("page", "page_comment"):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS tenant_id text")
        conn.execute("UPDATE page p SET tenant_id = s.tenant_id FROM space s WHERE s.id = p.space_id "
                     "AND p.tenant_id IS DISTINCT FROM s.tenant_id")
        conn.execute("UPDATE page_comment c SET tenant_id = p.tenant_id FROM page p WHERE p.id = c.page_id "
                     "AND c.tenant_id IS DISTINCT FROM p.tenant_id")
        conn.execute("""
            CREATE OR REPLACE FUNCTION page_tenant() RETURNS trigger AS $$
            BEGIN NEW.tenant_id := (SELECT tenant_id FROM space WHERE id = NEW.space_id); RETURN NEW; END $$ LANGUAGE plpgsql;
            CREATE OR REPLACE FUNCTION page_comment_tenant() RETURNS trigger AS $$
            BEGIN NEW.tenant_id := (SELECT tenant_id FROM page WHERE id = NEW.page_id); RETURN NEW; END $$ LANGUAGE plpgsql;
            DROP TRIGGER IF EXISTS page_tenant ON page;
            CREATE TRIGGER page_tenant BEFORE INSERT OR UPDATE OF space_id ON page FOR EACH ROW EXECUTE FUNCTION page_tenant();
            DROP TRIGGER IF EXISTS page_comment_tenant ON page_comment;
            CREATE TRIGGER page_comment_tenant BEFORE INSERT ON page_comment FOR EACH ROW EXECUTE FUNCTION page_comment_tenant();
        """)


def _tid(uid: str) -> str:
    """The caller's organisation (403 without one)."""
    return workspace.tenant_of(uid).tenant_id


def _uid(request: Request) -> str:
    uid = request.headers.get("x-auto-ontology-user-id")
    if not uid:
        raise HTTPException(401, "No user")
    return uid


def _jsonable(x: Any) -> Any:
    return json.loads(json.dumps(x, default=str))


def people(tenant_id: str | None = None) -> list[dict[str, Any]]:
    """The app's users (colleagues to share with and mention): from the web app's auth tables; with a tenant_id,
    only the people of that organisation."""
    try:
        with psycopg.connect(store._dsn("auto_ontology"), row_factory=dict_row) as c:
            rows = c.execute(
                'SELECT id, name, email, image FROM frontend."user" WHERE COALESCE(banned, false) = false ORDER BY lower(name)'
            ).fetchall()
    except Exception:  # noqa: BLE001 — sharing still works by id when the list is not readable
        return []
    if tenant_id is None:
        return rows
    return [p for p in rows if workspace.tenant_id_of_user(p["id"]) == tenant_id]


def _person(uid: str) -> dict[str, Any]:
    for p in people():
        if p["id"] == uid:
            return p
    return {"id": uid, "name": uid, "email": "", "image": None}


def personal_space(uid: str) -> dict[str, Any]:
    """The person's own "My canvas" in their organisation."""
    _ensure()
    tid = _tid(uid)
    row = store._q("SELECT * FROM space WHERE tenant_id=%s AND personal_owner=%s", (tid, uid), one=True)
    if row:
        return row
    row = store._q("INSERT INTO space (name, personal_owner, created_by, tenant_id) VALUES (%s,%s,%s,%s) "
                   "ON CONFLICT (tenant_id, personal_owner) WHERE personal_owner IS NOT NULL DO UPDATE SET updated_at=space.updated_at "
                   "RETURNING *", (PERSONAL_NAME, uid, uid, tid), one=True)
    store._q("INSERT INTO space_member (space_id, user_id, role, added_by) VALUES (%s,%s,'owner',%s) ON CONFLICT DO NOTHING",
             (row["id"], uid, uid))
    return row


def space_role(space_id: int, uid: str) -> str | None:
    _ensure()
    r = store._q("SELECT m.role FROM space_member m JOIN space s ON s.id = m.space_id "
                 "WHERE m.space_id=%s AND m.user_id=%s AND s.tenant_id=%s", (space_id, uid, _tid(uid)), one=True)
    return r["role"] if r else None


def page_role(page_id: int, uid: str) -> tuple[dict[str, Any], str | None]:
    _ensure()
    row = store._q("SELECT p.id, p.space_id, p.title, p.created_by, p.updated_at, p.created_at, s.name AS space_name, "
                   "s.personal_owner, m.role FROM page p JOIN space s ON s.id = p.space_id "
                   "LEFT JOIN space_member m ON m.space_id = p.space_id AND m.user_id = %s WHERE p.id=%s AND s.tenant_id=%s",
                   (uid, page_id, _tid(uid)), one=True)
    if not row:
        raise HTTPException(404, "No such page")
    return row, row["role"]


def _need(role: str | None, at_least: str) -> None:
    if not role:
        raise HTTPException(404, "No such page")
    if RANK[role] < RANK[at_least]:
        raise HTTPException(403, "You can view this page but not change it")


def page_snapshot(page_id: int, user_id: str) -> dict[str, Any]:
    """The page as it is now (TipTap JSON + text), for the synthesis exports. Raises PermissionError."""
    _ensure()
    row = store._q("SELECT p.id, p.title, p.space_id, s.name AS space_name, p.snapshot, p.text, p.updated_at "
                   "FROM page p JOIN space s ON s.id = p.space_id JOIN space_member m ON m.space_id = p.space_id "
                   "AND m.user_id = %s WHERE p.id = %s AND s.tenant_id = %s", (user_id, page_id, _tid(user_id)), one=True)
    if not row:
        raise PermissionError("No access to this page")
    return {"id": row["id"], "title": row["title"], "space_id": row["space_id"], "space_name": row["space_name"],
            "doc": row["snapshot"] or {"type": "doc", "content": []}, "text": row["text"] or "",
            "updated_at": row["updated_at"]}


def saved_answers(doc: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Every saved chat answer (eclAnswer node) in a page's TipTap JSON."""
    out: list[dict[str, Any]] = []

    def walk(n: Any) -> None:
        if not isinstance(n, dict):
            return
        if n.get("type") == "eclAnswer":
            try:
                a = json.loads((n.get("attrs") or {}).get("data") or "{}")
                if isinstance(a, dict):
                    out.append(a)
            except (TypeError, ValueError):
                pass
        for c in n.get("content") or []:
            walk(c)

    walk(doc or {})
    return out


# ---------------------------------------------------------------- spaces


@router.get("/canvas/me")
async def me(request: Request) -> dict:
    uid = _uid(request)

    def go():
        mine = personal_space(uid)
        spaces = store._q("""
            SELECT s.id, s.name, s.icon, s.personal_owner IS NOT NULL AS personal, m.role, s.updated_at,
                   (SELECT count(*) FROM page p WHERE p.space_id = s.id) AS pages,
                   (SELECT count(*) FROM space_member x WHERE x.space_id = s.id) AS members,
                   (SELECT max(p.updated_at) FROM page p WHERE p.space_id = s.id) AS last_edit
              FROM space s JOIN space_member m ON m.space_id = s.id AND m.user_id = %s
             WHERE s.tenant_id = %s
             ORDER BY (s.personal_owner IS NOT NULL) DESC, COALESCE((SELECT max(p.updated_at) FROM page p WHERE p.space_id = s.id), s.updated_at) DESC
        """, (uid, mine["tenant_id"]))
        agent = _agent(uid)
        return {"personal_space_id": mine["id"], "spaces": spaces, "me": _person(uid), "agent": agent}

    return _jsonable(await run_in_threadpool(go))


class SpaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    icon: str = Field(default="", max_length=8)


@router.post("/canvas/spaces")
async def create_space(body: SpaceIn, request: Request) -> dict:
    uid = _uid(request)

    def go():
        _ensure()
        row = store._q("INSERT INTO space (name, icon, created_by, tenant_id) VALUES (%s,%s,%s,%s) RETURNING *",
                       (body.name.strip(), body.icon, uid, _tid(uid)), one=True)
        store._q("INSERT INTO space_member (space_id, user_id, role, added_by) VALUES (%s,%s,'owner',%s)", (row["id"], uid, uid))
        return row

    return _jsonable(await run_in_threadpool(go))


@router.get("/canvas/spaces/{space_id}")
async def get_space(space_id: int, request: Request, q: str = "") -> dict:
    uid = _uid(request)

    def go():
        role = space_role(space_id, uid)
        if not role:
            raise HTTPException(404, "No such space")
        space = store._q("SELECT id, name, icon, personal_owner IS NOT NULL AS personal, created_by, created_at, updated_at FROM space WHERE id=%s",
                         (space_id,), one=True)
        like = f"%{q.strip()}%" if q.strip() else None
        pages = store._q("SELECT id, title, created_by, updated_by, created_at, updated_at, left(text, 220) AS excerpt "
                         "FROM page WHERE space_id=%s AND (%s::text IS NULL OR title ILIKE %s OR text ILIKE %s) ORDER BY updated_at DESC",
                         (space_id, like, like, like))
        folks = {p["id"]: p for p in people(_tid(uid))}
        members = store._q("SELECT user_id, role, added_at FROM space_member WHERE space_id=%s ORDER BY added_at", (space_id,))
        for m in members:
            p = folks.get(m["user_id"], {})
            m["name"], m["email"], m["image"] = p.get("name", m["user_id"]), p.get("email", ""), p.get("image")
        for pg in pages:
            pg["updated_by_name"] = folks.get(pg["updated_by"] or pg["created_by"], {}).get("name", "")
        return {"space": space, "role": role, "members": members, "pages": pages}

    return _jsonable(await run_in_threadpool(go))


@router.patch("/canvas/spaces/{space_id}")
async def rename_space(space_id: int, body: SpaceIn, request: Request) -> dict:
    uid = _uid(request)

    def go():
        role = space_role(space_id, uid)
        _need(role, "owner")
        return store._q("UPDATE space SET name=%s, icon=%s, updated_at=now() WHERE id=%s RETURNING *", (body.name.strip(), body.icon, space_id), one=True)

    return _jsonable(await run_in_threadpool(go))


@router.delete("/canvas/spaces/{space_id}")
async def delete_space(space_id: int, request: Request) -> dict:
    uid = _uid(request)

    def go():
        _need(space_role(space_id, uid), "owner")
        if store._q("SELECT 1 FROM space WHERE id=%s AND personal_owner IS NOT NULL", (space_id,), one=True):
            raise HTTPException(400, "Your own canvas cannot be deleted")
        store._q("DELETE FROM space WHERE id=%s", (space_id,))
        return {"deleted": space_id}

    return await run_in_threadpool(go)


class MemberIn(BaseModel):
    user_id: str = Field(min_length=1, max_length=200)
    role: Literal["owner", "editor", "viewer"] = "editor"


@router.put("/canvas/spaces/{space_id}/members")
async def put_member(space_id: int, body: MemberIn, request: Request) -> dict:
    uid = _uid(request)

    def go():
        _need(space_role(space_id, uid), "owner")
        if store._q("SELECT 1 FROM space WHERE id=%s AND personal_owner IS NOT NULL", (space_id,), one=True):
            raise HTTPException(400, "Your own canvas is private: add the page to a shared space to work on it together")
        if body.user_id != uid and not any(p["id"] == body.user_id for p in people(_tid(uid))):
            raise HTTPException(404, "No such colleague")  # only people of the same organisation
        if body.user_id == uid and body.role != "owner" and store._q(
                "SELECT count(*) AS n FROM space_member WHERE space_id=%s AND role='owner'", (space_id,), one=True)["n"] <= 1:
            raise HTTPException(400, "A space keeps at least one owner")
        store._q("INSERT INTO space_member (space_id, user_id, role, added_by) VALUES (%s,%s,%s,%s) "
                 "ON CONFLICT (space_id, user_id) DO UPDATE SET role=EXCLUDED.role", (space_id, body.user_id, body.role, uid))
        return {"space_id": space_id, "user_id": body.user_id, "role": body.role}

    return await run_in_threadpool(go)


@router.delete("/canvas/spaces/{space_id}/members/{member_id}")
async def remove_member(space_id: int, member_id: str, request: Request) -> dict:
    uid = _uid(request)

    def go():
        role = space_role(space_id, uid)
        if member_id != uid:
            _need(role, "owner")
        elif not role:
            raise HTTPException(404, "No such space")
        target = space_role(space_id, member_id)
        if target == "owner" and store._q("SELECT count(*) AS n FROM space_member WHERE space_id=%s AND role='owner'",
                                          (space_id,), one=True)["n"] <= 1:
            raise HTTPException(400, "A space keeps at least one owner")
        store._q("DELETE FROM space_member WHERE space_id=%s AND user_id=%s", (space_id, member_id))
        return {"removed": member_id}

    return await run_in_threadpool(go)


@router.get("/canvas/people")
async def list_people(request: Request) -> list:
    uid = _uid(request)
    return _jsonable(await run_in_threadpool(lambda: people(_tid(uid))))


# ---------------------------------------------------------------- pages


class PageIn(BaseModel):
    title: str = Field(default="Untitled", max_length=200)


@router.post("/canvas/spaces/{space_id}/pages")
async def create_page(space_id: int, body: PageIn, request: Request) -> dict:
    uid = _uid(request)

    def go():
        _need(space_role(space_id, uid), "editor")
        row = store._q("INSERT INTO page (space_id, title, created_by, updated_by) VALUES (%s,%s,%s,%s) "
                       "RETURNING id, space_id, title, created_by, created_at, updated_at",
                       (space_id, body.title.strip() or "Untitled", uid, uid), one=True)
        store._q("UPDATE space SET updated_at=now() WHERE id=%s", (space_id,))
        return row

    return _jsonable(await run_in_threadpool(go))


@router.post("/canvas/me/canvas")
async def my_canvas(request: Request) -> dict:
    """The page the chat's canvas opens: the last page edited in "My canvas", or a new one."""
    uid = _uid(request)

    def go():
        sp = personal_space(uid)
        row = store._q("SELECT id, space_id, title, updated_at FROM page WHERE space_id=%s ORDER BY updated_at DESC LIMIT 1", (sp["id"],), one=True)
        if not row:
            row = store._q("INSERT INTO page (space_id, title, created_by, updated_by) VALUES (%s,'Canvas',%s,%s) "
                           "RETURNING id, space_id, title, updated_at", (sp["id"], uid, uid), one=True)
        return row

    return _jsonable(await run_in_threadpool(go))


@router.get("/canvas/pages")
async def recent_pages(request: Request, q: str = "", limit: int = 30) -> list:
    """Pages I can open, most recently changed first (the canvas page picker)."""
    uid = _uid(request)

    def go():
        _ensure()
        tid = personal_space(uid)["tenant_id"]
        like = f"%{q.strip()}%" if q.strip() else None
        return store._q("""
            SELECT p.id, p.title, p.space_id, s.name AS space_name, s.personal_owner IS NOT NULL AS personal, m.role, p.updated_at
              FROM page p JOIN space s ON s.id = p.space_id JOIN space_member m ON m.space_id = p.space_id AND m.user_id = %s
             WHERE s.tenant_id = %s AND (%s::text IS NULL OR p.title ILIKE %s OR p.text ILIKE %s)
             ORDER BY p.updated_at DESC LIMIT %s""", (uid, tid, like, like, like, max(1, min(limit, 100))))

    return _jsonable(await run_in_threadpool(go))


@router.get("/canvas/pages/{page_id}")
async def get_page(page_id: int, request: Request) -> dict:
    uid = _uid(request)

    def go():
        row, role = page_role(page_id, uid)
        if not role:
            raise HTTPException(404, "No such page")
        return {"page": {k: row[k] for k in ("id", "space_id", "title", "created_by", "created_at", "updated_at")},
                "space": {"id": row["space_id"], "name": row["space_name"], "personal": row["personal_owner"] is not None},
                "role": role, "can_edit": RANK[role] >= RANK["editor"], "me": _person(uid), "agent": _agent(uid)}

    return _jsonable(await run_in_threadpool(go))


@router.get("/canvas/pages/{page_id}/access")
async def page_access(page_id: int, request: Request) -> dict:
    """For the collab token (minted by the web app): may this person open / change this page?"""
    uid = _uid(request)

    def go():
        try:
            _, role = page_role(page_id, uid)
        except HTTPException:
            role = None
        return {"page_id": page_id, "user_id": uid, "name": _person(uid)["name"], "role": role,
                "can_read": role is not None, "can_edit": bool(role) and RANK[role] >= RANK["editor"]}

    return await run_in_threadpool(go)


class PagePatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    space_id: int | None = None


@router.patch("/canvas/pages/{page_id}")
async def patch_page(page_id: int, body: PagePatch, request: Request) -> dict:
    uid = _uid(request)

    def go():
        _, role = page_role(page_id, uid)
        _need(role, "editor")
        if body.space_id is not None:
            _need(space_role(body.space_id, uid), "editor")  # adding a page to a space needs edit rights there too
            store._q("UPDATE page SET space_id=%s, updated_at=now() WHERE id=%s", (body.space_id, page_id))
            store._q("UPDATE space SET updated_at=now() WHERE id=%s", (body.space_id,))
        if body.title is not None:
            store._q("UPDATE page SET title=%s, updated_at=now(), updated_by=%s WHERE id=%s", (body.title.strip() or "Untitled", uid, page_id))
        return store._q("SELECT id, space_id, title, updated_at FROM page WHERE id=%s", (page_id,), one=True)

    return _jsonable(await run_in_threadpool(go))


@router.delete("/canvas/pages/{page_id}")
async def delete_page(page_id: int, request: Request) -> dict:
    uid = _uid(request)

    def go():
        row, role = page_role(page_id, uid)
        _need(role, "editor")
        if role != "owner" and row["created_by"] != uid:
            raise HTTPException(403, "Only the page's author or the space owner deletes a page")
        store._q("DELETE FROM page WHERE id=%s", (page_id,))
        return {"deleted": page_id}

    return await run_in_threadpool(go)


# ---------------------------------------------------------------- comments and mentions


class Mention(BaseModel):
    kind: Literal["person", "agent", "date"]
    id: str = Field(default="", max_length=200)
    name: str = Field(default="", max_length=200)


class CommentIn(BaseModel):
    thread_id: int | None = None
    mark_id: str = Field(default="", max_length=80)
    anchor_text: str = Field(default="", max_length=4000)
    body: str = Field(min_length=1, max_length=4000)
    mentions: list[Mention] = Field(default_factory=list)


def _threads(page_id: int) -> list[dict[str, Any]]:
    rows = store._q("SELECT * FROM page_comment WHERE page_id=%s ORDER BY created_at, id", (page_id,))
    threads: dict[int, dict[str, Any]] = {}
    for r in rows:
        tid = r["thread_id"] or r["id"]
        if tid not in threads:
            threads[tid] = {"id": tid, "mark_id": r["mark_id"], "anchor_text": r["anchor_text"], "status": r["status"],
                            "created_at": r["created_at"], "comments": []}
        threads[tid]["comments"].append(r)
        if r["id"] == tid:
            threads[tid].update(mark_id=r["mark_id"], anchor_text=r["anchor_text"], status=r["status"])
    return list(threads.values())


@router.get("/canvas/pages/{page_id}/comments")
async def list_comments(page_id: int, request: Request) -> list:
    uid = _uid(request)

    def go():
        _, role = page_role(page_id, uid)
        if not role:
            raise HTTPException(404, "No such page")
        return _threads(page_id)

    return _jsonable(await run_in_threadpool(go))


@router.post("/canvas/pages/{page_id}/comments")
async def add_comment(page_id: int, body: CommentIn, request: Request) -> dict:
    uid = _uid(request)

    def go():
        _, role = page_role(page_id, uid)
        _need(role, "viewer")  # viewers can comment; only editors change the page
        me_ = _person(uid)
        mentions = [m.model_dump() for m in body.mentions]
        if body.thread_id:
            root = store._q("SELECT id FROM page_comment WHERE id=%s AND page_id=%s AND thread_id IS NULL", (body.thread_id, page_id), one=True)
            if not root:
                raise HTTPException(404, "No such thread")
            row = store._q("INSERT INTO page_comment (page_id, thread_id, author_kind, author_id, author_name, body, mentions) "
                           "VALUES (%s,%s,'user',%s,%s,%s,%s) RETURNING *",
                           (page_id, body.thread_id, uid, me_["name"], body.body, json.dumps(mentions)), one=True)
            store._q("UPDATE page_comment SET status='open', updated_at=now() WHERE id=%s", (body.thread_id,))
        else:
            row = store._q("INSERT INTO page_comment (page_id, mark_id, anchor_text, author_kind, author_id, author_name, body, mentions) "
                           "VALUES (%s,%s,%s,'user',%s,%s,%s,%s) RETURNING *",
                           (page_id, body.mark_id, body.anchor_text, uid, me_["name"], body.body, json.dumps(mentions)), one=True)
        return row

    return _jsonable(await run_in_threadpool(go))


class CommentPatch(BaseModel):
    status: Literal["open", "resolved"] | None = None
    body: str | None = Field(default=None, min_length=1, max_length=4000)
    action_status: Literal["applied", "undone"] | None = None


@router.patch("/canvas/comments/{comment_id}")
async def patch_comment(comment_id: int, body: CommentPatch, request: Request) -> dict:
    uid = _uid(request)

    def go():
        _ensure()
        c = store._q("SELECT * FROM page_comment WHERE id=%s", (comment_id,), one=True)
        if not c:
            raise HTTPException(404, "No such comment")
        _, role = page_role(c["page_id"], uid)
        _need(role, "viewer")
        if body.status is not None:
            store._q("UPDATE page_comment SET status=%s, updated_at=now() WHERE id=%s", (body.status, c["thread_id"] or c["id"]))
        if body.body is not None:
            if c["author_kind"] != "user" or c["author_id"] != uid:
                raise HTTPException(403, "Only the author edits a comment")
            store._q("UPDATE page_comment SET body=%s, updated_at=now() WHERE id=%s", (body.body, comment_id))
        if body.action_status is not None:
            _need(role, "editor")
            if not c["action"]:
                raise HTTPException(400, "This comment changed nothing")
            store._q("UPDATE page_comment SET action = action || jsonb_build_object('status', %s::text, 'by', %s::text), "
                     "updated_at=now() WHERE id=%s", (body.action_status, uid, comment_id))
        return store._q("SELECT * FROM page_comment WHERE id=%s", (comment_id,), one=True)

    return _jsonable(await run_in_threadpool(go))


@router.delete("/canvas/comments/{comment_id}")
async def delete_comment(comment_id: int, request: Request) -> dict:
    uid = _uid(request)

    def go():
        _ensure()
        c = store._q("SELECT * FROM page_comment WHERE id=%s", (comment_id,), one=True)
        if not c:
            raise HTTPException(404, "No such comment")
        _, role = page_role(c["page_id"], uid)
        if not (c["author_kind"] == "user" and c["author_id"] == uid) and role != "owner":
            raise HTTPException(403, "Only the author or the space owner deletes a comment")
        store._q("DELETE FROM page_comment WHERE id=%s OR thread_id=%s", (comment_id, comment_id))
        return {"deleted": comment_id}

    return await run_in_threadpool(go)


@router.get("/canvas/mentions")
async def my_mentions(request: Request) -> list:
    """Comments that mention me, on pages I can still open, newest first."""
    uid = _uid(request)

    def go():
        _ensure()
        return store._q("""
            SELECT c.id, c.page_id, COALESCE(c.thread_id, c.id) AS thread_id, c.author_name, c.author_kind, c.body, c.created_at,
                   p.title AS page_title, s.name AS space_name
              FROM page_comment c JOIN page p ON p.id = c.page_id JOIN space s ON s.id = p.space_id
              JOIN space_member m ON m.space_id = p.space_id AND m.user_id = %s
             WHERE s.tenant_id = %s AND c.mentions @> %s::jsonb
             ORDER BY c.created_at DESC LIMIT 50""", (uid, _tid(uid), json.dumps([{"kind": "person", "id": uid}])))

    return _jsonable(await run_in_threadpool(go))


# ---------------------------------------------------------------- the agent


def _agent(uid: str) -> dict[str, Any]:
    """The reader's one agent (name and look), whichever version of personal.py is running."""
    try:
        fn = getattr(personal, "agent", None)
        if fn:
            a = fn(uid)
            return {"name": a.get("name") or "Noor", "look": a.get("look")}
        d = personal._dot(uid, "chat")
        return {"name": d.get("name") or "Noor", "look": d.get("look")}
    except Exception:  # noqa: BLE001
        return {"name": "Noor", "look": None}


def _voice(uid: str) -> str:
    try:
        return personal.skill_text(uid, "canvas")  # type: ignore[arg-type]
    except Exception:  # noqa: BLE001 — an older personal.py without a canvas skill
        try:
            return personal.persona_prompt(uid)
        except Exception:  # noqa: BLE001
            return ""


_NUM = re.compile(r"[-+−]?\d[\d,]*(?:\.\d+)?")
_IDS = re.compile(r"\b[A-Z][A-Z0-9]{1,9}-\d+(?:-\d+)*\b")  # account, asset and order ids (e.g. ACC-00143, PMP-101): names, not figures


def _numbers(text: str) -> list[float]:
    out = []
    for t in _NUM.findall(_IDS.sub("", text or "")):
        try:
            out.append(abs(float(t.replace(",", "").replace("−", "-"))))
        except ValueError:
            continue
    return out


def _allowed(evidence: str, answers: list[dict[str, Any]]) -> list[float]:
    """Every figure the agent may write: as the page writes it, and each row value as people write it
    ($162.9M is 162903456.78; 9.3% is 0.093)."""
    allowed = set(_numbers(evidence))
    for a in answers:
        for r in (a.get("rows") or [])[:200]:
            for v in (r or {}).values():
                if isinstance(v, bool):
                    continue
                try:
                    f = abs(float(v))
                except (TypeError, ValueError):
                    allowed.update(_numbers(str(v)))
                    continue
                allowed.update({f, f / 1e3, f / 1e6, f / 1e9, f * 100})
    return sorted(allowed)


def ungrounded(text: str, evidence: str, answers: list[dict[str, Any]]) -> list[str]:
    allowed = _allowed(evidence, answers)
    bad = []
    for n in _numbers(text):
        if n <= 31 and float(n).is_integer():
            continue  # days, months, stage numbers, ranks
        if 1990 <= n <= 2100 and float(n).is_integer():
            continue  # years
        if any(abs(n - a) <= max(abs(a) * 0.006, 0.051) for a in allowed):
            continue
        bad.append(f"{n:g}")
    return sorted(set(bad))


class AgentIn(BaseModel):
    mode: Literal["auto", "rewrite", "answer", "write"] = "auto"
    instruction: str = Field(min_length=1, max_length=2000)
    selection: str = Field(default="", max_length=8000)
    context: str = Field(default="", max_length=20000)
    thread_id: int | None = None
    mark_id: str = Field(default="", max_length=80)


class AgentOut(BaseModel):
    kind: Literal["rewrite", "answer", "write"] = Field(description="rewrite: a replacement for the selected text; answer: a reply; write: new content for the page")
    text: str = Field(description="The replacement text, the reply, or the new content in Markdown")


AGENT_SYSTEM = """You are {name}, the analyst agent of {org}, working in a shared page with the user's colleagues.
The page is about {org}'s own data ({brief}). Write in plain business language.{domain}

RULES
- Use ONLY figures that appear in the page, the selected text, the saved answers or the ORGANISATION FIGURES below
  (its dashboards' headline figures for the current period and the one before). Never compute new figures, never
  estimate, never round differently than written. If a figure is not there, say so in words.
- No preamble, no talk about yourself or these rules; write only the result.
- Keep the language of the selection/page unless the instruction asks for another.

{task}

{voice}"""

TASKS = {
    "rewrite": "TASK: rewrite ONLY the selected text as instructed. kind = rewrite. Return just the replacement text "
               "(no quotes, no markdown headings), about as long as the original unless told otherwise.",
    "answer": "TASK: answer ONLY the question asked, in two or three sentences (at most 70 words). Quote the figure exactly "
              "and say where on the page it comes from, by quoting its heading or phrase. Add no other figures, trends or advice "
              "the question did not ask for. kind = answer.",
    "write": "TASK: write new content to insert into the page, as instructed, in Markdown: '## ' headings, '- ' bullets, "
             "'1. ' numbered steps, **bold**, short paragraphs; no tables, no code, at most 300 words. kind = write.",
    "auto": "TASK: decide. If the instruction asks to change the selected text (rephrase, shorten, translate, simplify, "
            "replace, correct, make it …), kind = rewrite and return only the replacement text. If it asks a question, "
            "kind = answer and reply to only what is asked, in two or three sentences.",
}


def run_agent(page_id: int, uid: str, body: AgentIn) -> dict[str, Any]:
    _ensure()
    row, role = page_role(page_id, uid)
    _need(role, "viewer")
    if body.mode in ("rewrite", "write") and RANK[role] < RANK["editor"]:
        raise HTTPException(403, "You can view this page but not change it")
    snap = store._q("SELECT snapshot, text FROM page WHERE id=%s", (page_id,), one=True) or {}
    answers = saved_answers(snap.get("snapshot"))
    page_text = (snap.get("text") or "")[:12000]
    answer_lines = []
    for i, a in enumerate(answers[:12], 1):
        rows = a.get("rows") or []
        answer_lines.append(f"Saved answer {i}: {a.get('question', '')}\n{(a.get('text') or '')[:800]}\n"
                            f"Rows ({len(rows)}): {json.dumps(rows[:30], default=str)[:3000]}")
    t = workspace.tenant_of(uid)
    org_facts = _org_facts(t, uid)
    evidence = "\n\n".join(x for x in [page_text, body.selection, body.context[:6000], org_facts] if x)
    ask = (f"PAGE: {row['title']}\n{page_text}\n\n" + ("\n\n".join(answer_lines) + "\n\n" if answer_lines else "")
           + (f"ORGANISATION FIGURES ({t.display_name}'s dashboards, the current period compared with the one before;"
              f" quote figures exactly as written here):\n{org_facts}\n\n" if org_facts else "")
           + (f"SELECTED TEXT:\n{body.selection}\n\n" if body.selection else "")
           + f"INSTRUCTION: {body.instruction}")
    agent = _agent(uid)
    system = AGENT_SYSTEM.format(name=agent["name"], org=t.display_name, brief=t.domain_brief or "its business",
                                 domain=("\n" + _module_text(t, "canvas_domain")) if _module_text(t, "canvas_domain") else "", task=TASKS[body.mode], voice=_voice(uid))
    fast = body.mode in ("rewrite", "answer", "auto")
    base = str(getattr(get_llm_client(), "model_name", ""))
    # web search (the reader's setting): only for answers and new writing, never to change the organisation's figures
    web = body.mode in ("answer", "write", "auto") and _web_allowed(uid)
    if web:
        system += WEB_RULES.format(regulation=_module_text(t, "regulation") or DEFAULT_REGULATION)
    model = base + ("-fast" if fast else "") + ("-web" if web else "")
    llm = get_llm_client(model=model, max_tokens=2048 if fast else 3000)
    out: AgentOut | None = None
    misses: list[str] = []
    attempts = 0
    while attempts < 3:
        attempts += 1
        msgs = [SystemMessage(content=system), HumanMessage(content=ask)]
        if misses:
            msgs.append(HumanMessage(content="Your previous draft used figures that are not in the page, the saved answers or the organisation figures: "
                                     + ", ".join(misses) + ". Write it again using only figures that appear there, exactly as written."))
        draft = _as_page_writer(t, lambda: invoke_with_structured_output(llm, msgs, AgentOut))
        if draft is None:
            continue
        out = draft
        # a figure from the web carries its source in the same sentence and is not the organisation's figure
        misses = ungrounded(_without_sourced(draft.text) if web else draft.text, evidence, answers)
        if not misses:
            break
    if out is None:
        raise HTTPException(502, "The agent gave no usable answer; try again")
    kind = body.mode if body.mode != "auto" else out.kind
    if kind == "write" and body.mode == "auto":
        kind = "answer"
    if kind == "rewrite" and (not body.selection or RANK[role] < RANK["editor"]):
        kind = "answer"
    text = out.text.strip()
    result: dict[str, Any] = {"kind": kind, "text": text, "grounded": not misses, "ungrounded_numbers": misses,
                              "attempts": attempts, "agent": agent}
    if body.thread_id:
        root = store._q("SELECT id, mark_id FROM page_comment WHERE id=%s AND page_id=%s AND thread_id IS NULL",
                        (body.thread_id, page_id), one=True)
        if not root:
            raise HTTPException(404, "No such thread")
        if kind == "rewrite":
            reply = f"Replaced “{_short(body.selection)}” with “{_short(text)}”."
            action = {"type": "rewrite", "before": body.selection, "after": text, "mark_id": body.mark_id or root["mark_id"],
                      "status": "applied", "by": uid}
        else:
            reply, action = text, None
        result["comment"] = store._q(
            "INSERT INTO page_comment (page_id, thread_id, author_kind, author_id, author_name, body, action) "
            "VALUES (%s,%s,'agent',%s,%s,%s,%s) RETURNING *",
            (page_id, body.thread_id, f"agent:{uid}", agent["name"], reply, json.dumps(action) if action else None), one=True)
    return result


WEB_RULES = """

WEB: you may search the web for definitions, {regulation} and market context. Never take a figure about this
organisation or its own data from the web. Every figure you take from the web is followed in the same sentence by
its source in brackets, e.g. "(source: ifrs.org)"."""

# Guidance by the modules an organisation uses (never by its name), from the module folders' prompt files
# (modules/<id>/prompts/canvas_domain.md, regulation.md); every other organisation gets the plain wording above.
DEFAULT_REGULATION = "the accounting standards and regulation that apply to the organisation's business"


def _as_page_writer(t: Any, call: Any) -> Any:
    """Run a canvas model call as the organisation's page writer (a module's own, else the dashboard builder)."""
    from auto_ontology.server import agents_registry  # noqa: PLC0415

    agent = next((a for m in (getattr(t, "modules", ()) or ())
                  if (a := agents_registry.module_agent_id(m, "canvas"))), None) or "dashboard_builder"
    with agents_registry.acting(agent):
        return call()


def _module_text(t: tenancy.Tenant, name: str) -> str:
    try:
        from modules._platform import guidance  # noqa: PLC0415

        return guidance.for_tenant(t, name)
    except ImportError:
        return ""


def _org_facts(t: tenancy.Tenant, uid: str) -> str:
    """The organisation's headline figures from its own dashboards (every value a dashboard row), so the agent
    can add them to a page — each one checked against this text."""
    try:
        return workspace.facts_text(t, uid)[:9000]
    except Exception:  # noqa: BLE001 — without the data the agent still works on the page itself
        return ""


def _web_allowed(uid: str) -> bool:
    try:
        return bool(personal.web_search_allowed(uid))
    except Exception:  # noqa: BLE001 — an older personal.py: no web
        return False


def _without_sourced(text: str) -> str:
    """The text without the sentences that cite a web source (their figures are not the organisation's)."""
    return " ".join(s for s in re.split(r"(?<=[.!?])\s+", text) if "(source:" not in s.lower())


def _short(s: str, n: int = 90) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


@router.post("/canvas/pages/{page_id}/agent")
async def page_agent(page_id: int, body: AgentIn, request: Request) -> dict:
    uid = _uid(request)
    return _jsonable(await run_in_threadpool(run_agent, page_id, uid, body))
