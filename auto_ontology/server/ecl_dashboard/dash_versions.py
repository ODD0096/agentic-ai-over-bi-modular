# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Versions of a custom dashboard, and approval of changes to what is already on it.

A dashboard is a program of named statements (``countryBars = Bars("ECL by Country", ...)``). Every change
made with a prompt becomes a version that records the prompt, who gave it and what it did to the
statements: added, changed or removed. A change that only adds is applied at once; a change that alters or
removes something already on the dashboard waits as a proposal until the person approves it. Every version
stays in the history and can be restored. Versions are kept when a dashboard is deleted.
"""

from __future__ import annotations

import json
import re
from typing import Any

from . import store

_START = re.compile(r"^(\$?[A-Za-z_]\w*)\s*=\s*(.*)$")
_IDENT = re.compile(r"(?<![\w$.\"])([A-Za-z_]\w*)\b")
_TYPE = re.compile(r"^@?([A-Za-z_]\w*)\s*\(")
_TITLE = re.compile(r'^\s*@?\w+\s*\(\s*"([^"]*)"')


def _ensure() -> None:
    store._q("""
        CREATE TABLE IF NOT EXISTS custom_dashboard_version (
            id bigserial PRIMARY KEY,
            dashboard_id bigint NOT NULL,
            no int NOT NULL,
            name text NOT NULL,
            source text NOT NULL,
            prompt text NOT NULL DEFAULT '',
            kind text NOT NULL DEFAULT 'edit',
            changes jsonb NOT NULL DEFAULT '{}',
            status text NOT NULL DEFAULT 'applied',
            created_by text NOT NULL DEFAULT '',
            created_at timestamptz NOT NULL DEFAULT now(),
            decided_by text,
            decided_at timestamptz
        );
        CREATE INDEX IF NOT EXISTS custom_dashboard_version_dash ON custom_dashboard_version (dashboard_id, no);
        CREATE INDEX IF NOT EXISTS custom_dashboard_version_user ON custom_dashboard_version (created_by, created_at DESC);
    """)


# ---------------------------------------------------------------- what a change does

def statements(source: str) -> dict[str, str]:
    """Name -> right-hand side (whitespace folded); a statement runs on until the next ``name =`` line."""
    out: dict[str, str] = {}
    name: str | None = None
    for line in (source or "").splitlines():
        m = _START.match(line.strip()) if line[:1] not in (" ", "\t") else None
        if m:
            name = m.group(1)
            out[name] = m.group(2)
        elif name and line.strip():
            out[name] += " " + line.strip()
    return {k: re.sub(r"\s+", " ", v).strip() for k, v in out.items()}


def _visible(st: dict[str, str]) -> set[str]:
    """The statements the page shows or reads: everything reachable from ``root``."""
    seen: set[str] = set()
    todo = ["root"] if "root" in st else []
    while todo:
        n = todo.pop()
        if n in seen or n not in st:
            continue
        seen.add(n)
        rhs = re.sub(r'"(?:[^"\\]|\\.)*"', '""', st[n])  # not inside strings
        todo += [t for t in _IDENT.findall(rhs) if t in st and t not in seen]
    return seen


def _part(name: str, rhs: str) -> dict[str, str]:
    t = _TYPE.match(rhs)
    title = _TITLE.match(rhs)
    return {"name": name, "type": t.group(1) if t else "value", "title": title.group(1) if title else ""}


def diff(old: str, new: str) -> dict[str, list[dict[str, str]]]:
    """What a new program does to the old one. ``root`` (the layout) and ``$`` state are not parts."""
    a, b = statements(old), statements(new)
    va, vb = _visible(a), _visible(b)
    part = lambda n: n != "root" and not n.startswith("$")  # noqa: E731
    new_names = vb - va
    added = [_part(n, b[n]) for n in sorted(new_names) if part(n)]
    removed = [_part(n, a[n]) for n in sorted(va - vb) if part(n)]
    changed = [_part(n, b[n]) for n in sorted(va & vb) if part(n) and a[n] != _without(b[n], new_names)]
    return {"added": added, "changed": changed, "removed": removed}


def _without(rhs: str, names: set[str]) -> str:
    """A container that only gained new parts in its list is not changed: take the new names out again."""
    for n in names:
        rhs = re.sub(rf"\s*,\s*\b{re.escape(n)}\b(?!\s*[.(])|\b{re.escape(n)}\b(?!\s*[.(])\s*,\s*|\b{re.escape(n)}\b(?!\s*[.(])", "", rhs)
    return rhs


def needs_approval(changes: dict[str, list]) -> bool:
    return bool(changes.get("changed") or changes.get("removed"))


# ---------------------------------------------------------------- the history

_COLS = "id, dashboard_id, no, name, prompt, kind, changes, status, created_by, created_at, decided_by, decided_at"


def _next_no(dash_id: int) -> int:
    row = store._q("SELECT coalesce(max(no), 0) + 1 AS n FROM custom_dashboard_version WHERE dashboard_id=%s", (dash_id,), one=True)
    return int(row["n"])


def add(dash_id: int, name: str, source: str, prompt: str, kind: str, changes: dict, status: str, user: str) -> dict[str, Any]:
    _ensure()
    if status == "pending":  # one open proposal at a time: a newer one replaces it
        store._q("UPDATE custom_dashboard_version SET status='superseded', decided_at=now() "
                 "WHERE dashboard_id=%s AND status='pending'", (dash_id,))
    return store._q(f"INSERT INTO custom_dashboard_version (dashboard_id, no, name, source, prompt, kind, changes, status, created_by) "
                    f"VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING {_COLS}",
                    (dash_id, _next_no(dash_id), name, source, prompt, kind, json.dumps(changes), status, user), one=True)


def backfill(dash: dict[str, Any]) -> None:
    """Dashboards made before versions existed start their history at what they show now."""
    _ensure()
    if not store._q("SELECT 1 FROM custom_dashboard_version WHERE dashboard_id=%s LIMIT 1", (dash["id"],)):
        add(dash["id"], dash["name"], dash["source"], dash.get("prompt") or "", "create",
            diff("", dash["source"]), "applied", "")


def history(dash_id: int) -> list[dict[str, Any]]:
    _ensure()
    return store._q(f"SELECT {_COLS} FROM custom_dashboard_version WHERE dashboard_id=%s ORDER BY no DESC", (dash_id,))


def get(dash_id: int, version_id: int) -> dict[str, Any] | None:
    _ensure()
    return store._q(f"SELECT {_COLS}, source FROM custom_dashboard_version WHERE dashboard_id=%s AND id=%s",
                    (dash_id, version_id), one=True)


def pending(dash_id: int) -> dict[str, Any] | None:
    _ensure()
    return store._q(f"SELECT {_COLS}, source FROM custom_dashboard_version WHERE dashboard_id=%s AND status='pending' "
                    "ORDER BY no DESC LIMIT 1", (dash_id,), one=True)


def decide(version_id: int, status: str, user: str) -> None:
    store._q("UPDATE custom_dashboard_version SET status=%s, decided_by=%s, decided_at=now() WHERE id=%s",
             (status, user, version_id))


def recent_prompts(user: str, limit: int = 5) -> list[str]:
    """The person's own recent dashboard requests that were kept: their taste, for the next composition."""
    _ensure()
    rows = store._q("SELECT prompt, max(created_at) AS at FROM custom_dashboard_version "
                    "WHERE created_by=%s AND status='applied' AND prompt <> '' GROUP BY prompt ORDER BY at DESC LIMIT %s",
                    (user, limit))
    return [r["prompt"] for r in rows]


def my_prompts(user: str, limit: int = 30) -> list[dict[str, Any]]:
    """Every dashboard request the person made, newest first, for Personalization."""
    _ensure()
    return store._q("SELECT v.id, v.dashboard_id, v.no, v.prompt, v.kind, v.status, v.created_at, v.name "
                    "FROM custom_dashboard_version v WHERE v.created_by=%s AND v.prompt <> '' "
                    "ORDER BY v.created_at DESC LIMIT %s", (user, limit))
