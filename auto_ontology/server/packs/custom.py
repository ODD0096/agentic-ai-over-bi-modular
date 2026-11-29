"""Your own dashboards, for any organisation with a dashboard pack.

A person assembles a dashboard from two kinds of tile:

  - a tile of the organisation's pack, by reference (dashboard id + tile id): it is drawn from the same query, the same
    cache and the same definitions as on the curated dashboard, so there is one copy of each figure;
  - an approved forecast of the organisation's predictions, by reference (prediction id + widget kind + horizon): it is
    drawn from the latest official forecast run every time, and shows an empty state once no approved forecast is left;
  - an AI-made tile: the person asks a question, the model writes ONE read-only SELECT on the organisation's own tables
    plus a tile type and the columns to draw. The server checks the statement (one read-only SELECT, only tables of the
    organisation's catalog, only the known period and filter tokens), runs it on the organisation's database only and
    shows the rows before the person adds the tile. Stored tiles are checked again every time they run.

Dashboards are stored per person in `platform_store` (`user_dashboard`, every row carries its tenant and owner) and can
be shared with everyone in the same organisation. Only the owner changes or deletes one. A request for a dashboard of
another organisation answers 404 and is recorded as a denial.
"""

from __future__ import annotations

import json
import logging
import os
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Literal

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from auto_ontology.server import tenancy, text_sql_policy

from . import dashboards, tenantdb

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_TILES = 24
MAX_DASHBOARDS = 40
TITLE_MAX = 80
QUESTION_MAX = 400
ROW_CAP = 500
HORIZON_MAX = 36
AI_TYPES = ("kpis", "line", "bars", "stacked", "pareto", "table")
FORMATS = (
    "money",
    "money2",
    "pct",
    "pct2",
    "number",
    "number1",
    "number2",
    "date",
    "text",
)
# what each AI tile type needs from the result, and what it may also use
NEEDS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "kpis": (("label", "value"), ("prev",)),
    "line": (("x", "value"), ("series",)),
    "stacked": (("x", "value"), ("series",)),
    "bars": (("label", "value"), ("prev",)),
    "pareto": (("label", "value"), ()),
    "table": ((), ()),
}
_IDENT = re.compile(r"^[A-Za-z_][\w]{0,62}$")
_ANY_TOKEN = re.compile(r"(?<![:\w]):([A-Za-z_]\w*)")
_FROM_IN_CALL = re.compile(
    r"\b(?:extract|substring|trim|overlay|position)\s*\([^()]*?\bfrom\b", re.I
)
_AI_BAD = re.compile(
    r"\b(into|pg_\w+|information_schema|set_config|current_setting|dblink|lo_\w+)\b",
    re.I,
)


# ----------------------------------------------------------------------------------------------- pure rules


def clean_title(raw: Any) -> str:
    title = " ".join(str(raw or "").split())
    if not title:
        raise ValueError("Give the dashboard a name.")
    if len(title) > TITLE_MAX:
        raise ValueError(f"A name has at most {TITLE_MAX} characters.")
    return title


def ai_guard(
    sql: str, known_tables: set[str], filter_ids: tuple[str, ...] = ("division",)
) -> tuple[str, list[str]]:
    """An AI-written statement, accepted only if it is one read-only SELECT on the organisation's own catalogued tables
    using only the known period and filter tokens. Returns the statement and the tables it reads; ValueError otherwise."""
    q = tenantdb.guard(sql)
    bare = re.sub(r"'[^']*'", "''", q)
    bad = _AI_BAD.search(bare)
    if bad:
        raise ValueError(
            f"The statement uses {bad.group(1)!r}, which a dashboard tile may not use."
        )
    allowed = {
        "cur_start",
        "cur_end",
        "prev_start",
        "prev_end",
        "trend_start",
        "asof",
        *filter_ids,
    }
    unknown = sorted({t for t in _ANY_TOKEN.findall(bare)} - allowed)
    if unknown:
        raise ValueError(f"Unknown token(s): {', '.join(':' + u for u in unknown)}.")
    # EXTRACT(field FROM x.col), SUBSTRING(x.col FROM …), TRIM(… FROM x.col) name a column, not a table
    scan = _FROM_IN_CALL.sub(" ", bare)
    used = sorted({t.lower() for t in dashboards._TABLE.findall(scan)})
    if not used:
        raise ValueError(
            "The statement must read at least one schema-qualified table (schema.table)."
        )
    outside = [t for t in used if t not in known_tables]
    if outside:
        raise ValueError(
            f"Not a table of your organisation's data: {', '.join(outside)}."
        )
    return q, used


def validate_spec(spec: dict[str, Any]) -> dict[str, Any]:
    """The tile type, format and column mapping of an AI tile; ValueError for anything the renderer cannot draw."""
    kind = spec.get("type")
    if kind not in AI_TYPES:
        raise ValueError(
            f"Unknown tile type {kind!r}; use one of {', '.join(AI_TYPES)}."
        )
    fmt = spec.get("format") or "number"
    if fmt not in FORMATS:
        raise ValueError(f"Unknown number format {fmt!r}.")
    mapping = {k: v for k, v in (spec.get("mapping") or {}).items() if v}
    need, may = NEEDS[kind]
    missing = [k for k in need if k not in mapping]
    if missing:
        raise ValueError(f"A {kind} tile needs the column(s) {', '.join(missing)}.")
    extra = [k for k in mapping if k not in need + may]
    if extra:
        raise ValueError(f"A {kind} tile does not use {', '.join(extra)}.")
    for k, col in mapping.items():
        if not isinstance(col, str) or not _IDENT.match(col):
            raise ValueError(f"{k} must name one result column.")
    title = " ".join(str(spec.get("title") or "").split())[:TITLE_MAX] or "AI tile"
    return {
        "type": kind,
        "format": fmt,
        "mapping": mapping,
        "title": title,
        "subtitle": (" ".join(str(spec.get("subtitle") or "").split())[:160] or None),
        "x_type": spec.get("x_type")
        if spec.get("x_type") in ("month", "day")
        else None,
        "better": spec.get("better") if spec.get("better") in ("up", "down") else None,
    }


def apply_mapping(
    spec: dict[str, Any], rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """The result rows in the shape the tile type draws (renamed columns only: no value is changed or made up)."""
    rows = rows[:ROW_CAP]
    kind, mapping = spec["type"], spec["mapping"]
    if rows:
        cols = set(rows[0])
        absent = [c for c in mapping.values() if c not in cols]
        if absent:
            raise ValueError(
                f"The result has no column {', '.join(absent)} (it has {', '.join(sorted(cols))})."
            )
    if kind == "table":
        return rows
    out = []
    for r in rows:
        o = {k: r.get(col) for k, col in mapping.items()}
        if kind in ("line", "stacked") and "series" not in mapping:
            o["series"] = spec["title"]
        if kind == "kpis":
            o.update(
                format=spec["format"],
                better=spec.get("better") or "up",
                how="this period against the previous one",
            )
        out.append(o)
    return out


def limited(sql: str) -> str:
    return f"SELECT * FROM (\n{sql}\n) AS tile LIMIT {ROW_CAP}"


# ----------------------------------------------------------------------------------------------- grid layout
#
# Each tile keeps its place on a 12-column grid as ``layout`` = {x, y, w, h} (columns and rows of ROW_PX). A tile
# without one (every tile made before the grid) is placed in order, first fit, at a size that suits its type; the
# browser shows the same grid as one column on a phone, in the order of the rows.

GRID_COLS = 12
GRID_ROWS_MAX = 400
H_MAX = 16


def default_size(tile_type: str | None, span: int | None = None) -> tuple[int, int]:
    """Width and height (grid cells) for a tile that was never placed: headline figures run the full width."""
    if tile_type == "kpis" or span == 3 or tile_type == "openui":
        return GRID_COLS, 3 if tile_type == "kpis" else 8
    if span == 2:
        return 8, 6
    if tile_type == "table":
        return 6, 6
    return 4, 6


def _valid_box(b: Any) -> dict[str, int] | None:
    if not isinstance(b, dict):
        return None
    try:
        x, y, w, h = (int(b[k]) for k in ("x", "y", "w", "h"))
    except (KeyError, TypeError, ValueError):
        return None
    if any(isinstance(b[k], bool) for k in ("x", "y", "w", "h")):
        return None
    if not (0 <= x < GRID_COLS and 1 <= w <= GRID_COLS and x + w <= GRID_COLS and 0 <= y < GRID_ROWS_MAX
            and 1 <= h <= H_MAX):
        return None
    return {"x": x, "y": y, "w": w, "h": h}


def _cells(b: dict[str, int]) -> set[tuple[int, int]]:
    return {(b["x"] + i, b["y"] + j) for i in range(b["w"]) for j in range(b["h"])}


def place(tiles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every tile with a layout: a stored, valid one is kept (unless it overlaps one placed before it); the others
    are put, in order, at the first free place from the top. Nothing else of a tile changes."""
    taken: set[tuple[int, int]] = set()
    out: list[dict[str, Any] | None] = [None] * len(tiles)
    todo = []
    for i, t in enumerate(tiles):
        b = _valid_box(t.get("layout"))
        if b and not (_cells(b) & taken):
            taken |= _cells(b)
            out[i] = {**t, "layout": b}
        else:
            todo.append(i)
    for i in todo:
        t = tiles[i]
        w, h = default_size(t.get("type"), t.get("span"))
        y = 0
        while True:
            spot = next(
                (x for x in range(GRID_COLS - w + 1)
                 if not (_cells({"x": x, "y": y, "w": w, "h": h}) & taken)),
                None,
            )
            if spot is not None:
                b = {"x": spot, "y": y, "w": w, "h": h}
                break
            y += 1
        taken |= _cells(b)
        out[i] = {**t, "layout": b}
    return [t for t in out if t is not None]


def apply_layout(tiles: list[dict[str, Any]], layout: dict[str, Any]) -> list[dict[str, Any]]:
    """The tiles with the places the person gave them (some or all tiles); ValueError for an unknown tile, a place
    outside the grid or two tiles on the same cells. The stored order follows the grid (top to bottom, left to right)
    so a phone, a report and a deck read the tiles as the screen shows them."""
    keys = {t["key"] for t in tiles}
    unknown = sorted(set(layout) - keys)
    if unknown:
        raise ValueError(f"No such tile on this dashboard: {', '.join(unknown)}.")
    boxes: dict[str, dict[str, int]] = {}
    for k, raw in layout.items():
        b = _valid_box(raw)
        if b is None:
            raise ValueError(
                f"A tile's place is x 0–{GRID_COLS - 1}, width 1–{GRID_COLS} within {GRID_COLS} columns, "
                f"height 1–{H_MAX}."
            )
        boxes[k] = b
    merged = [{**t, "layout": boxes.get(t["key"], t.get("layout"))} for t in tiles]
    taken: set[tuple[int, int]] = set()
    for t in merged:
        b = _valid_box(t.get("layout"))
        if b is None:
            continue
        if _cells(b) & taken:
            raise ValueError("Two tiles cannot take the same place on the grid.")
        taken |= _cells(b)
    return sorted(
        merged,
        key=lambda t: (
            (_valid_box(t.get("layout")) or {"y": GRID_ROWS_MAX})["y"],
            (_valid_box(t.get("layout")) or {"x": 0})["x"],
        ),
    )


def at_bottom(tiles: list[dict[str, Any]], tile: dict[str, Any], tile_type: str | None) -> dict[str, Any]:
    """A new tile goes under the others once every tile has its place (otherwise it is placed with them, first fit)."""
    boxes = [_valid_box(t.get("layout")) for t in tiles]
    if not all(boxes):
        return tile
    w, h = default_size(tile_type)
    return {**tile, "layout": {"x": 0, "y": max((b["y"] + b["h"] for b in boxes if b), default=0), "w": w, "h": h}}


def reorder(tiles: list[dict[str, Any]], order: list[str]) -> list[dict[str, Any]]:
    """The tiles in a new order; the order must name every tile exactly once."""
    keys = [t["key"] for t in tiles]
    if sorted(order) != sorted(keys) or len(set(order)) != len(order):
        raise ValueError(
            "The new order must list every tile of the dashboard exactly once."
        )
    by = {t["key"]: t for t in tiles}
    return [by[k] for k in order]


# ----------------------------------------------------------------------------------------------- store


_ready = False


def _conn(row_factory: Any = None) -> psycopg.Connection:
    global _ready
    tenancy.ensure()
    c = (
        psycopg.connect(tenancy._dsn(tenancy.DB), row_factory=row_factory)
        if row_factory
        else psycopg.connect(tenancy._dsn(tenancy.DB))
    )
    if not _ready:
        c.execute("""
            CREATE TABLE IF NOT EXISTS user_dashboard (
                id bigserial PRIMARY KEY,
                tenant_id text NOT NULL,
                owner_id text NOT NULL,
                title text NOT NULL,
                shared boolean NOT NULL DEFAULT false,
                tiles jsonb NOT NULL DEFAULT '[]'::jsonb,
                created_at timestamptz NOT NULL DEFAULT now(),
                updated_at timestamptz NOT NULL DEFAULT now()
            );
            CREATE INDEX IF NOT EXISTS user_dashboard_tenant_owner ON user_dashboard (tenant_id, owner_id);
            CREATE TABLE IF NOT EXISTS user_dashboard_tile_proposal (
                id text PRIMARY KEY,
                tenant_id text NOT NULL,
                owner_id text NOT NULL,
                question text NOT NULL,
                spec jsonb NOT NULL,
                created_at timestamptz NOT NULL DEFAULT now()
            );
        """)
        c.commit()
        _ready = True
    return c


def _uid(request: Request) -> str:
    return request.headers.get(tenancy.USER_HEADER) or ""


def _names(ids: list[str]) -> dict[str, str]:
    try:
        with psycopg.connect(
            tenancy._dsn(os.environ.get("POSTGRES_DATABASE", "auto_ontology"))
        ) as c:
            return dict(
                c.execute(
                    'SELECT id, name FROM frontend."user" WHERE id = ANY(%s)', (ids,)
                ).fetchall()
            )
    except Exception:  # noqa: BLE001 — a name is a courtesy
        return {}


def _summary(
    r: dict[str, Any], uid: str, names: dict[str, str] | None = None
) -> dict[str, Any]:
    return {
        "id": r["id"],
        "title": r["title"],
        "shared": r["shared"],
        "mine": r["owner_id"] == uid,
        "owner_name": (names or {}).get(r["owner_id"]),
        "tiles": [
            {
                k: t.get(k)
                for k in (
                    "key",
                    "source",
                    "dashboard_id",
                    "tile_id",
                    "title",
                    "question",
                    "spec_id",
                    "kind",
                    "horizon",
                    "layout",
                    "placement_id",
                    "instance_id",
                    "logical_id",
                )
            }
            for t in r["tiles"]
        ],
        "updated_at": r["updated_at"].isoformat() if r.get("updated_at") else None,
    }


def _fetch(
    c: psycopg.Connection, tenant: tenancy.Tenant, uid: str, dash_id: int, write: bool
) -> dict[str, Any]:
    r = c.execute(
        "SELECT * FROM user_dashboard WHERE id=%s" + (" FOR UPDATE" if write else ""),
        (dash_id,),
    ).fetchone()
    if r is not None and r["tenant_id"] != tenant.tenant_id:
        tenancy.record_denial(
            uid, tenant.tenant_id, f"user_dashboard:{dash_id}", "dashboard"
        )
        r = None
    if r is None or not (r["owner_id"] == uid or r["shared"]):
        raise HTTPException(404, "No such dashboard.")
    if write and r["owner_id"] != uid:
        raise HTTPException(
            403, "Only the person who made this dashboard can change it."
        )
    return r


def list_mine(tenant: tenancy.Tenant, uid: str) -> dict[str, Any]:
    dashboards.pack_or_widgets(tenant)
    with _conn(dict_row) as c:
        rows = c.execute(
            "SELECT * FROM user_dashboard WHERE tenant_id=%s AND (owner_id=%s OR shared) ORDER BY owner_id<>%s, created_at",
            (tenant.tenant_id, uid, uid),
        ).fetchall()
    # a colleague's shared dashboard: everyone sees it until an administrator pushes it to business functions
    from . import admin  # noqa: PLC0415

    cache: dict[str, Any] = {}
    rows = [r for r in rows if r["owner_id"] == uid or admin.sees(tenant, uid, f"mine:{r['id']}", None, custom=True, cache=cache)]
    names = _names(sorted({r["owner_id"] for r in rows if r["owner_id"] != uid}))
    return {"dashboards": [_summary(r, uid, names) for r in rows]}


def create(tenant: tenancy.Tenant, uid: str, title: str) -> dict[str, Any]:
    dashboards.pack_or_widgets(tenant)
    with _conn(dict_row) as c:
        n = c.execute(
            "SELECT count(*) AS n FROM user_dashboard WHERE tenant_id=%s AND owner_id=%s",
            (tenant.tenant_id, uid),
        ).fetchone()
        if n["n"] >= MAX_DASHBOARDS:
            raise HTTPException(
                422, f"You can keep at most {MAX_DASHBOARDS} dashboards."
            )
        r = c.execute(
            "INSERT INTO user_dashboard (tenant_id, owner_id, title) VALUES (%s, %s, %s) RETURNING *",
            (tenant.tenant_id, uid, title),
        ).fetchone()
    return _summary(r, uid)


def change(tenant: tenancy.Tenant, uid: str, dash_id: int, fn: Any) -> dict[str, Any]:
    """Read-modify-write one of your own dashboards in one transaction."""
    with _conn(dict_row) as c:
        r = _fetch(c, tenant, uid, dash_id, write=True)
        title, shared, tiles = fn(r)
        r = c.execute(
            "UPDATE user_dashboard SET title=%s, shared=%s, tiles=%s, updated_at=now() WHERE id=%s RETURNING *",
            (title, shared, json.dumps(tiles), dash_id),
        ).fetchone()
    return _summary(r, uid)


def remove(tenant: tenancy.Tenant, uid: str, dash_id: int) -> dict[str, Any]:
    with _conn(dict_row) as c:
        _fetch(c, tenant, uid, dash_id, write=True)
        c.execute("DELETE FROM user_dashboard WHERE id=%s", (dash_id,))
    return {"deleted": dash_id}


# ----------------------------------------------------------------------------------------------- tiles


def library(tenant: tenancy.Tenant) -> dict[str, Any]:
    """Every tile of the organisation's pack, grouped by dashboard (no figures)."""
    pack = dashboards.pack_for(tenant)
    return {
        "dashboards": [
            {
                "id": d["id"],
                "title": d["title"],
                "tiles": [
                    {
                        "tile_id": t["id"],
                        "type": t["type"],
                        "title": _tile_title(t, d),
                        "subtitle": t.get("subtitle"),
                    }
                    for t in d["tiles"]
                ],
            }
            for d in pack["dashboards"]
        ]
    }


def _tile_title(t: dict[str, Any], d: dict[str, Any]) -> str:
    return t.get("title") or (
        f"Headline figures · {d['title']}" if t["type"] == "kpis" else t["id"]
    )


def _filter_ids(pack: dict[str, Any]) -> tuple[str, ...]:
    return tuple(f["id"] for f in pack.get("filters", []))


def _run_ai(
    tenant: tenancy.Tenant,
    tile: dict[str, Any],
    values: dict[str, Any],
    known: set[str],
    filter_ids: tuple[str, ...],
    names: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    out = {k: v for k, v in tile.items() if k not in ("mapping",)}
    out["id"] = tile.get("key") or "proposal"
    out["ask"] = tile.get("question")
    try:
        spec = validate_spec(tile)
        sql, used = ai_guard(tile["sql"], known, filter_ids)
        out["sources"] = used
        rows = tenantdb.query(
            tenant.catalog_database, dashboards.render(limited(sql), values)
        )
        out["rows"] = apply_mapping(spec, rows)
    except Exception as exc:  # noqa: BLE001 — one tile failing never blanks the dashboard
        out.setdefault("sources", [])
        out["rows"] = []
        out["error"] = f"This tile could not be read: {str(exc).splitlines()[0][:200]}"
    out["source_labels"] = dashboards.label_sources(out["sources"], names or {})
    return out


# ----------------------------------------------------------------------------------------------- forecast tiles


def _forecast_kinds() -> dict[str, str]:
    from auto_ontology.server.predict.insights import KINDS  # noqa: PLC0415 — the predict module is heavy

    return dict(KINDS)


def _forecast_data(tenant_id: str, spec_id: int, horizon: int | None) -> dict[str, Any] | None:
    from auto_ontology.server.predict.insights import forecast_payload  # noqa: PLC0415

    return forecast_payload(tenant_id, spec_id, horizon)


def forecast_ref(spec_id: Any, kind: Any, horizon: Any, title: Any, kinds: dict[str, str]) -> dict[str, Any]:
    """A forecast tile as stored: a reference (prediction, widget kind, horizon, title); ValueError when it is not one."""
    if not isinstance(spec_id, int) or isinstance(spec_id, bool) or spec_id <= 0:
        raise ValueError("Pick a prediction.")
    if kind not in kinds:
        raise ValueError(f"Unknown forecast widget {kind!r}; use one of {', '.join(kinds)}.")
    if horizon is not None and (not isinstance(horizon, int) or isinstance(horizon, bool) or not 1 <= horizon <= HORIZON_MAX):
        raise ValueError(f"The horizon is 1 to {HORIZON_MAX} months.")
    clean = " ".join(str(title or "").split())[:TITLE_MAX]
    return {"source": "forecast", "spec_id": spec_id, "kind": kind, "horizon": horizon, "title": clean or None}


def _run_forecast(tenant: tenancy.Tenant, t: dict[str, Any]) -> dict[str, Any]:
    out = {
        "id": t["key"], "key": t["key"], "source": "forecast", "type": "forecast", "kind": t.get("kind"),
        "spec_id": t.get("spec_id"), "horizon": t.get("horizon"), "title": t.get("title"),
        "sources": [], "source_labels": [], "rows": [], "forecast": None,
    }
    try:
        data = _forecast_data(tenant.tenant_id, int(t["spec_id"]), t.get("horizon"))
    except Exception as exc:  # noqa: BLE001 — one tile failing never blanks the dashboard
        logger.warning("forecast tile %s: %s", t.get("key"), exc)
        data = None
    if data is None:
        out["notice"] = "This forecast has no approved run any more, so there is nothing to show. Remove the tile or wait for a new approved forecast."
        return out
    out["forecast"] = data
    out["title"] = out["title"] or data.get("name")
    out["ask"] = f"What drives the forecast of {data.get('name')}?"
    return out


def _forecasts_in_scope(tenant: tenancy.Tenant, uid: str) -> None:
    """403 for a reader whose FP&A scope is narrower than the organisation: company forecasts are not theirs (PF-P1-07)."""
    from auto_ontology.server.fpa import forecast as fpa_forecast  # noqa: PLC0415

    if fpa_forecast.limited(tenant.tenant_id, uid):
        raise HTTPException(403, {"code": "ACCESS_DENIED", "message": fpa_forecast.OUTSIDE_SCOPE})


def forecast_preview(tenant: tenancy.Tenant, spec_id: int, kind: str, horizon: int | None) -> dict[str, Any]:
    kinds = _forecast_kinds()
    try:
        forecast_ref(spec_id, kind, horizon, None, kinds)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    data = _forecast_data(tenant.tenant_id, spec_id, horizon)
    if data is None:
        raise HTTPException(409, "This prediction has no approved forecast.")
    return {"kind": kind, "kind_label": kinds[kind], "horizon": horizon, "data": data}


class AiTileDraft(BaseModel):
    title: str = Field(description="Short tile title in business words")
    subtitle: str | None = Field(
        None, description="One line: unit and what is compared, e.g. 'Monthly, USD'"
    )
    type: Literal["kpis", "line", "bars", "stacked", "pareto", "table"]
    format: Literal[
        "money", "money2", "pct", "pct2", "number", "number1", "number2", "date", "text"
    ] = "number"
    sql: str = Field(
        description="ONE read-only PostgreSQL SELECT (or WITH … SELECT) statement"
    )
    x: str | None = Field(
        None, description="line/stacked: the result column with the date (x axis)"
    )
    series: str | None = Field(
        None, description="line/stacked: the result column naming the series (optional)"
    )
    label: str | None = Field(
        None, description="kpis/bars/pareto: the result column with the row label"
    )
    value: str | None = Field(None, description="the result column with the figure")
    prev: str | None = Field(
        None,
        description="kpis/bars: the result column with the previous period's figure (optional)",
    )
    x_type: Literal["month", "day"] | None = None
    better: Literal["up", "down"] | None = Field(
        None, description="whether a higher figure is better (up) or worse (down)"
    )


AI_SYSTEM = """You turn a business question into ONE dashboard tile on the organisation's own data.
The organisation: {brief}.

Write one read-only PostgreSQL SELECT (a WITH … SELECT is fine) and choose how to draw it.
Rules:
- Use only the tables below, always schema-qualified (schema.table). No other database, no system catalogs.
- No INSERT/UPDATE/DELETE/DDL, no SELECT INTO, no semicolons, no comments.
- Period tokens the server fills with dates (use them instead of literal dates so the tile follows the period picker):
  :cur_start and :cur_end (this period), :prev_start and :prev_end (the same span just before), :trend_start (36
  months back, for trends), :asof (the last day of data). Example: WHERE d BETWEEN :cur_start AND :cur_end.
{filters}- Never type a figure into the SQL as a result; every figure comes from the data.
- Name result columns in snake_case and map them:
  kpis: one row per figure, label + value (+ prev for the previous period) — at most 6 rows;
  line: x (a date: month start or day) + value (+ series), ordered by x, from :trend_start (months) or :cur_start (days);
  stacked: x + series + value (monthly);
  bars: label + value (+ prev), at most 15 rows, ordered;
  pareto: label + value, largest first, at most 12 rows;
  table: up to 8 readable columns, at most 50 rows (no mapping needed).
- format: money (USD amounts), pct (a ratio 0–1), number, number1/number2 (decimals), text.

Tables:
{schema}"""


def _filters_hint(tenant: tenancy.Tenant, pack: dict[str, Any]) -> str:
    out = []
    for f in pack.get("filters", []):
        opts = ", ".join(
            f"'{o['value']}' ({o['label']})" for o in dashboards._options(tenant, f)
        )
        out.append(
            f"- :{f['id']} is the {f['label'].lower()} filter: 'all' or one of {opts}. Apply it when the data has that "
            f"dimension: (:{f['id']} = 'all' OR <column> = :{f['id']}).\n"
        )
    return "".join(out)


def _ask_model(messages: list[Any]) -> AiTileDraft | None:
    from auto_ontology.utils.llm_invoke import (
        get_llm_client,
        invoke_with_structured_output,
    )  # noqa: PLC0415

    return invoke_with_structured_output(
        get_llm_client(max_tokens=2048), messages, AiTileDraft
    )


def _budgeted(fn: Any) -> Any:
    """Count the model calls of a composer step against the organisation's AI budget (ai_budget)."""
    import functools  # noqa: PLC0415

    @functools.wraps(fn)
    def inner(tenant: tenancy.Tenant, *a: Any, **k: Any) -> Any:
        from auto_ontology.server import ai_budget  # noqa: PLC0415

        with ai_budget.for_tenant(getattr(tenant, "tenant_id", None), "other"):
            return fn(tenant, *a, **k)

    return inner


@_budgeted
def ai_tile(
    tenant: tenancy.Tenant,
    uid: str,
    question: str,
    period: str,
    filters: dict[str, str],
    origin: text_sql_policy.Origin = "dashboard_tile",
) -> dict[str, Any]:
    """The model proposes one tile for a question; the server checks and runs it before anyone may add it.

    The model writes SQL here, so this runs only for the person's own chat turn (ADR-14): the AI-tile box and the
    composer are refused before any model is called. Tiles already on a dashboard keep running their saved statement.
    """
    text_sql_policy.require(origin)
    question = " ".join(question.split())
    if not question:
        raise HTTPException(422, "Ask a question first.")
    if len(question) > QUESTION_MAX:
        raise HTTPException(422, f"A question has at most {QUESTION_MAX} characters.")
    pack = dashboards.pack_for(tenant)
    period = period or dashboards.default_period(pack)
    values = dashboards.filter_values(tenant, pack, period, filters, uid)
    values.update(dashboards.period_values(tenant, pack, period))
    db = tenant.catalog_database
    known = tenantdb.tables(db)
    if not known:
        raise HTTPException(503, "Your organisation's data is not in the catalog yet.")
    system = AI_SYSTEM.format(
        brief=tenant.domain_brief,
        filters=_filters_hint(tenant, pack),
        schema=tenantdb.schema_text(db),
    )
    messages: list[Any] = [
        SystemMessage(content=system),
        HumanMessage(content=question),
    ]
    fids = _filter_ids(pack)
    reason = ""
    for _attempt in range(3):
        try:
            draft = _ask_model(messages)
        except Exception as exc:  # noqa: BLE001
            logger.warning("AI tile: model unavailable: %s", exc)
            draft = None
        if draft is None:
            raise HTTPException(
                503,
                "The AI model is not available right now. Try again later or add a tile from the library.",
            )
        tile = {
            "source": "ai",
            "question": question,
            "sql": draft.sql,
            "title": draft.title,
            "subtitle": draft.subtitle,
            "type": draft.type,
            "format": draft.format,
            "x_type": draft.x_type,
            "better": draft.better,
            "mapping": {
                k: getattr(draft, k)
                for k in ("x", "series", "label", "value", "prev")
                if getattr(draft, k)
            },
        }
        try:
            spec = validate_spec(tile)
            sql, used = ai_guard(draft.sql, known, fids)
            rows = tenantdb.query(db, dashboards.render(limited(sql), values))
            apply_mapping(spec, rows)
            if not rows:
                raise ValueError("The statement returned no rows for this period.")
            tile.update(spec, sql=sql)
            break
        except Exception as exc:  # noqa: BLE001
            reason = str(exc).splitlines()[0][:300]
            messages += [
                AIMessage(content=json.dumps(draft.model_dump())),
                HumanMessage(
                    content=f"That tile was refused: {reason}\nFix it and answer again."
                ),
            ]
    else:
        raise HTTPException(
            422, f"The AI could not write a valid tile for this question: {reason}"
        )
    pid = uuid.uuid4().hex
    with _conn() as c:
        c.execute(
            "DELETE FROM user_dashboard_tile_proposal WHERE created_at < now() - interval '1 day'"
        )
        c.execute(
            "INSERT INTO user_dashboard_tile_proposal (id, tenant_id, owner_id, question, spec) VALUES (%s, %s, %s, %s, %s)",
            (pid, tenant.tenant_id, uid, question, json.dumps(tile)),
        )
    preview = _run_ai(tenant, tile, values, known, fids, dashboards.source_labels(tenant, pack))
    return {
        "proposal_id": pid,
        "tile": preview,
        "windows": {k: v.isoformat() for k, v in values.items() if isinstance(v, date)},
    }


def add_tile(
    tenant: tenancy.Tenant, uid: str, dash_id: int, body: AddTile
) -> dict[str, Any]:
    pack = dashboards.pack_for(tenant)
    if body.source == "pack":
        d = next((d for d in pack["dashboards"] if d["id"] == body.dashboard_id), None)
        t = next(
            (t for t in (d or {}).get("tiles", []) if t["id"] == body.tile_id), None
        )
        if d is None or t is None:
            raise HTTPException(404, "No such tile in your organisation's dashboards.")
        tile = {
            "source": "pack",
            "dashboard_id": d["id"],
            "tile_id": t["id"],
            "title": _tile_title(t, d),
        }
        kind = t["type"]
    elif body.source == "forecast":
        _forecasts_in_scope(tenant, uid)
        try:
            tile = forecast_ref(body.spec_id, body.kind, body.horizon, body.title, _forecast_kinds())
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        data = _forecast_data(tenant.tenant_id, tile["spec_id"], tile["horizon"])
        if data is None:
            raise HTTPException(409, "This prediction has no approved forecast.")
        tile["title"] = tile["title"] or data.get("name")
        kind = "forecast"
    else:
        with _conn(dict_row) as c:
            p = c.execute(
                "SELECT spec FROM user_dashboard_tile_proposal WHERE id=%s AND tenant_id=%s AND owner_id=%s",
                (body.proposal_id or "", tenant.tenant_id, uid),
            ).fetchone()
        if p is None:
            raise HTTPException(404, "That AI tile has expired. Ask again.")
        tile = p["spec"]
        kind = tile.get("type")
    tile["key"] = uuid.uuid4().hex[:12]

    def fn(r: dict[str, Any]) -> tuple[str, bool, list[dict[str, Any]]]:
        if len(r["tiles"]) >= MAX_TILES:
            raise HTTPException(422, f"A dashboard holds at most {MAX_TILES} tiles.")
        return r["title"], r["shared"], [*r["tiles"], at_bottom(r["tiles"], tile, kind)]

    return change(tenant, uid, dash_id, fn)


def render_dashboard(
    tenant: tenancy.Tenant, uid: str, dash_id: int, period: str, filters: dict[str, str]
) -> dict[str, Any]:
    """One of your (or a shared) dashboards: every tile with its rows, for a period and filters."""
    with _conn(dict_row) as c:
        r = _fetch(c, tenant, uid, dash_id, write=False)
    pack = dashboards.pack_or_widgets(tenant)
    period = period or dashboards.default_period(pack)
    values = dashboards.filter_values(tenant, pack, period, filters, uid)
    chosen = {f["id"]: values[f["id"]] for f in pack.get("filters", [])}
    values.update(dashboards.period_values(tenant, pack, period))
    specs: list[dict[str, Any]] = r["tiles"]
    curated: dict[str, dict[str, Any] | None] = {}
    for dash in {t["dashboard_id"] for t in specs if t.get("source") == "pack"}:
        try:
            curated[dash] = dashboards.dashboard(tenant, dash, period, filters, uid)
        except HTTPException:
            curated[dash] = None
    fids = _filter_ids(pack)
    from auto_ontology.server.fpa import forecast as fpa_forecast  # noqa: PLC0415

    forecast_hidden = fpa_forecast.limited(tenant.tenant_id, uid)
    has_ai = any(t.get("source") in ("ai", "chat") for t in specs)
    known = tenantdb.tables(tenant.catalog_database) if has_ai else set()
    names = dashboards.source_labels(tenant, pack) if has_ai else {}

    def one(t: dict[str, Any]) -> dict[str, Any]:
        if t.get("source") == "widget":
            return _run_widget(tenant, uid, t)
        if t.get("source") == "ai":
            return _run_ai(tenant, t, values, known, fids, names)
        if t.get("source") == "forecast":
            if forecast_hidden:  # company forecasts follow the FP&A scope (PF-P1-07)
                return {"id": t["key"], "key": t["key"], "source": "forecast", "type": "forecast", "rows": [],
                        "sources": [], "source_labels": [], "forecast": None, "title": t.get("title"),
                        "notice": fpa_forecast.OUTSIDE_SCOPE}
            return _run_forecast(tenant, t)
        if t.get("source") == "chat":
            return _run_chat(tenant, t, values, fids, names)
        if t.get("source") == "openui":
            # a page written in OpenUI Lang (the bank's earlier custom dashboards): the browser runs it; its charts
            # read the live data through their own tool, under this dashboard's filters and period
            return {"id": t["key"], "key": t["key"], "source": "openui", "type": "openui", "title": t.get("title"),
                    "program": t.get("program") or "", "tool": t.get("tool") or "", "sources": [], "rows": [], "span": 3}
        d = curated.get(t.get("dashboard_id", ""))
        hit = next(
            (x for x in (d or {}).get("tiles", []) if x["id"] == t.get("tile_id")), None
        )
        if hit is None:
            return {
                "id": t["key"],
                "key": t["key"],
                "source": "pack",
                "type": "table",
                "title": t.get("title"),
                "sources": [],
                "rows": [],
                "error": "This tile is no longer in your organisation's dashboards.",
            }
        return {
            **hit,
            "id": t["key"],
            "key": t["key"],
            "source": "pack",
            "dashboard_id": t["dashboard_id"],
            "tile_id": t["tile_id"],
            "title": hit.get("title") or t.get("title"),
            "from_title": d["title"] if d else None,
        }

    with ThreadPoolExecutor(max_workers=4) as ex:
        tiles = list(ex.map(one, specs))
    tiles = place([{**out, "layout": t.get("layout")} for out, t in zip(tiles, specs, strict=True)])
    seen_g: set[tuple[str, Any]] = set()
    glossary, targets, dataset = [], [], None
    for d in curated.values():
        if not d:
            continue
        dataset = dataset or d.get("dataset")
        for g in d["glossary"]:
            if (g["metric_id"], g.get("version")) not in seen_g:
                seen_g.add((g["metric_id"], g.get("version")))
                glossary.append(g)
        for t in d["targets"]:
            if t["metric_id"] not in {x["metric_id"] for x in targets}:
                targets.append(t)
    if dataset is None:
        dataset = (dashboards.pack_meta(tenant, pack).get("version") or [None])[0]
    names = _names([r["owner_id"]]) if r["owner_id"] != uid else {}
    return {
        **_summary(r, uid, names),
        "period": period,
        "period_label": dashboards.period_label(pack, period),
        "windows": {k: v.isoformat() for k, v in values.items() if isinstance(v, date)},
        "filters": chosen,
        "tiles": tiles,
        "glossary": glossary,
        "targets": targets,
        "dataset": dataset,
    }


# ----------------------------------------------------------------------------------------------- widget tiles
#
# A tile placed from the Widget Library (Step 02, ``auto_ontology/server/widgets``): the dashboard keeps a reference
# (placement and instance), the registry evaluates the saved instance in the READER's own scope (a shared dashboard
# never shows its owner's scope), and the result's status says why a tile has nothing to draw.


def _run_widget(tenant: tenancy.Tenant, uid: str, t: dict[str, Any]) -> dict[str, Any]:
    from auto_ontology.server.widgets import access as w_access  # noqa: PLC0415
    from auto_ontology.server.widgets import instances as w_instances  # noqa: PLC0415

    base = {"id": t["key"], "key": t["key"], "source": "widget", "type": "table", "title": t.get("title"),
            "sources": [], "rows": [], "placement_id": t.get("placement_id"), "instance_id": t.get("instance_id"),
            "logical_id": t.get("logical_id")}
    if not w_access.enabled():
        return {**base, "empty": "The widget registry is switched off."}
    try:
        res = w_instances.result(tenant, uid, str(t.get("instance_id") or ""))
    except HTTPException as exc:
        return {**base, "empty": "This widget is not available to you." if exc.status_code == 404 else str(exc.detail)}
    r = res.render or {}
    tile = {**base, **{k: v for k, v in r.items() if k != "tile_type"}, "type": r.get("tile_type") or "table",
            "title": t.get("title") or res.title, "subtitle": res.subtitle, "rows": res.rows,
            "source_labels": [{"table": e["ref"], "label": e.get("label") or e["ref"]} for e in res.evidence_refs
                              if e.get("kind") == "source"],
            "widget": {k: v for k, v in res.model_dump(mode="json").items() if k not in ("rows", "render")}}
    if res.data_status not in ("READY", "QUALIFIED"):
        tile["rows"] = []
        tile["empty"] = res.reason or "Nothing to show yet."
    return tile


def _sync_widgets(tenant: tenancy.Tenant, uid: str, dash_id: int, summary: dict[str, Any]) -> None:
    """Keep widget placements in step with a dashboard changed through these routes (layout only, no evaluation)."""
    try:
        from auto_ontology.server.widgets import access as w_access  # noqa: PLC0415
        from auto_ontology.server.widgets import placements as w_placements  # noqa: PLC0415

        if w_access.enabled():
            w_placements.sync_dashboard(tenant.tenant_id, uid, dash_id, summary.get("tiles") or [])
    except Exception:  # noqa: BLE001 — the dashboard change stands; the placement row is reconciled next time
        logger.warning("widget placements not synced for dashboard %s", dash_id, exc_info=True)


# ----------------------------------------------------------------------------------------------- tiles pinned from chat
#
# A visual of a chat answer, pinned to one of your own dashboards. No model runs here (ADR-14): the tile keeps the
# query the chat already ran for your own question, after the server has checked that it did — the statement is an
# assistant answer in your own conversation AND the gateway's call log (or, without the harness, the server-written
# analytics row) records that query for you in this organisation. It is then held to the AI-tile guard (one read-only
# SELECT on this organisation's catalogued tables) and re-run read-only through ``tenantdb.query`` every time the
# dashboard renders. The chat query names its own dates, so the tile keeps the question's period; when it can no
# longer be read, the rows read when it was pinned are shown, labelled as a snapshot with their date.

CHAT_VISUALS = ("line", "area", "bar", "hbar", "grouped-bar", "delta", "kpis", "table")
CHAT_FORMATS = {"currency": "money", "percent": "pct", "compact": "number", "number": "number"}
SNAPSHOT_ROWS = 200
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")


class ChatVisual(BaseModel):
    """How the chat drew the answer: the chart type, the x column and the value columns (none for a table)."""

    type: Literal["line", "area", "bar", "hbar", "grouped-bar", "delta", "kpis", "table"]
    x: str | None = None
    values: list[str] = Field(default_factory=list, max_length=8)
    labels: dict[str, str] = Field(default_factory=dict)
    format: Literal["number", "compact", "percent", "currency"] | None = None


class ChatPin(BaseModel):
    conversation_id: uuid.UUID
    sql: str = Field(min_length=1, max_length=20_000)
    visual: ChatVisual
    title: str | None = Field(None, max_length=200)


def _norm_sql(sql: str) -> str:
    return (sql or "").strip().rstrip(";").strip()


def _sql_hash(sql: str) -> str:
    import hashlib  # noqa: PLC0415

    return hashlib.sha256(sql.encode()).hexdigest()[:32]


def _conversation_answers(conversation_id: str, uid: str) -> list[dict[str, Any]]:
    """The answers with a query in one of your own conversations, each with the question it answered."""
    from auto_ontology.infra.postgres import FRONTEND_SCHEMA, get_postgres_connection_string  # noqa: PLC0415

    with psycopg.connect(get_postgres_connection_string(), connect_timeout=3, row_factory=dict_row) as c:
        return c.execute(
            f"SELECT m.sql_code, m.created_at, (SELECT u.content FROM {FRONTEND_SCHEMA}.messages u "  # noqa: S608
            "  WHERE u.conversation_id = m.conversation_id AND u.role = 'user' AND u.created_at <= m.created_at "
            "  ORDER BY u.created_at DESC LIMIT 1) AS question "
            f"FROM {FRONTEND_SCHEMA}.messages m JOIN {FRONTEND_SCHEMA}.conversations c ON c.id = m.conversation_id "
            "WHERE m.conversation_id = %s AND c.user_id = %s AND m.role = 'assistant' AND m.sql_code IS NOT NULL "
            "ORDER BY m.created_at DESC",
            (conversation_id, uid),
        ).fetchall()


def _ran_in_chat(tenant_id: str, uid: str, conversation_id: str, sql: str) -> bool:
    """Whether the server itself recorded this query as run by the chat for you: the gateway call log (tenant, person,
    conversation, data.sql_read, completed) or, when the harness is off, the analytics row the chat route writes.
    Messages can be added to a conversation from the browser; these two records cannot."""
    from auto_ontology.infra.postgres import FRONTEND_SCHEMA, get_postgres_connection_string  # noqa: PLC0415

    with psycopg.connect(get_postgres_connection_string(), connect_timeout=3) as c:
        try:
            hit = c.execute(
                "SELECT 1 FROM harness_rag.capability_call WHERE tenant_id = %s AND user_id = %s "
                "AND conversation_id = %s AND capability_id = 'data.sql_read' AND status = 'completed' "
                "AND input_hash = %s LIMIT 1",
                (tenant_id, uid, conversation_id, _sql_hash(sql)),
            ).fetchone()
        except psycopg.errors.UndefinedTable:
            c.rollback()
            hit = None
        if hit:
            return True
        return bool(
            c.execute(
                f"SELECT 1 FROM {FRONTEND_SCHEMA}.conversation_analytics WHERE user_id = %s AND sql = %s LIMIT 1",  # noqa: S608
                (uid, sql),
            ).fetchone()
        )


def chat_proof(tenant: tenancy.Tenant, uid: str, conversation_id: str, sql: str) -> dict[str, Any]:
    """The answer this query belongs to, once the server has confirmed the chat ran it for you; HTTP error otherwise."""
    want = _norm_sql(sql)
    hit = next((a for a in _conversation_answers(conversation_id, uid) if _norm_sql(a["sql_code"]) == want), None)
    if hit is None:
        raise HTTPException(404, "This answer is not in one of your conversations.")
    if not _ran_in_chat(tenant.tenant_id, uid, conversation_id, hit["sql_code"]):
        raise HTTPException(
            409, "This answer's query was not run by the chat for you in this organisation, so it cannot be pinned."
        )
    return hit


def chat_target(tenant: tenancy.Tenant, sql: str, filter_ids: tuple[str, ...] = ()) -> tuple[str, str, list[str]]:
    """The database a chat query reads (it names it as database.schema.table) and the statement on schema.table,
    held to the AI-tile guard on that database's catalogued tables. Only this organisation's databases."""
    dbs = set()
    out = sql
    for db in tenant.databases():
        pat = re.compile(rf'(?<![\w."]){re.escape(db)}\.(?=[A-Za-z_]\w*\.[A-Za-z_]\w*)', re.I)
        if pat.search(out):
            dbs.add(db)
            out = pat.sub("", out)
    if len(dbs) > 1:
        raise ValueError("The query reads more than one database.")
    db = next(iter(dbs), tenant.catalog_database)
    known = tenantdb.tables(db)
    q, used = ai_guard(out, known, filter_ids)
    return db, q, used


def _is_date(v: Any) -> bool:
    return isinstance(v, str) and bool(_DATE.match(v))


def chat_spec(visual: ChatVisual, title: str, columns: list[str], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The dashboard tile type for the chat's visual: line, bars, headline figures or a table. ValueError when the
    named columns are not in the result."""
    for c in [visual.x, *visual.values]:
        if c is not None and (not _IDENT.match(c) or c not in columns):
            raise ValueError(f"The answer has no column {c!r}.")
    values = [v for v in visual.values if v != visual.x] or [
        c for c in columns if c != visual.x and rows and isinstance(rows[0].get(c), (int, float))
    ]
    def label(c: str) -> str:
        given = " ".join(str(visual.labels.get(c) or "").split())
        if not given or given == c:  # a bare column name reads as words, as the chat shows it
            given = c.replace("_", " ").strip().capitalize()
        return given[:80]

    labels = {c: label(c) for c in columns}
    fmt = CHAT_FORMATS.get(visual.format or "number", "number")
    xs = [r.get(visual.x) for r in rows] if visual.x else []
    dated = bool(xs) and all(_is_date(v) for v in xs if v is not None)
    kind = "table"
    if visual.type == "kpis" or (len(rows) == 1 and values and visual.type != "table"):
        kind = "kpis"
    elif visual.type in ("line", "area", "grouped-bar") and visual.x and values and dated:
        kind = "line"
    elif visual.type in ("bar", "hbar", "delta") and visual.x and len(values) == 1:
        kind = "bars"
    elif visual.type in ("line", "area") and visual.x and len(values) == 1:
        kind = "bars"  # a line over categories reads as bars
    x_type = None
    if kind == "line":
        x_type = "month" if all(str(v)[8:10] == "01" for v in xs if v is not None) else "day"
    return {
        "type": kind,
        "visual": visual.type,
        "x": visual.x,
        "values": values,
        "labels": labels,
        "format": fmt,
        "x_type": x_type,
        "title": " ".join((title or "").split())[:TITLE_MAX] or "Pinned from chat",
    }


def chat_rows(spec: dict[str, Any], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The result rows in the shape the tile type draws: renamed or unpivoted columns only, no value changed."""
    rows = rows[:ROW_CAP]
    if rows:
        absent = [c for c in [spec.get("x"), *spec["values"]] if c and c not in rows[0]]
        if absent:
            raise ValueError(f"The result has no column {', '.join(absent)}.")
    labels, kind = spec["labels"], spec["type"]
    if kind == "kpis":
        r = rows[0] if rows else {}
        return [{"label": labels.get(c, c), "value": r.get(c), "format": spec["format"]} for c in spec["values"]][:6]
    if kind == "line":
        return [
            {"x": str(r.get(spec["x"]))[:10], "value": r.get(v), "series": labels.get(v, v)}
            for r in rows for v in spec["values"]
        ]
    if kind == "bars":
        v = spec["values"][0]
        return [{"label": r.get(spec["x"]), "value": r.get(v)} for r in rows]
    return rows


def _chat_columns(spec: dict[str, Any], rows: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    if spec["type"] != "table":
        return None
    cols = list(rows[0]) if rows else [c for c in spec["labels"]]
    return [
        {"key": c, "label": spec["labels"].get(c, c),
         **({"format": spec["format"]} if c in spec["values"] else {})}
        for c in cols
    ]


def _run_chat(
    tenant: tenancy.Tenant, t: dict[str, Any], values: dict[str, Any], filter_ids: tuple[str, ...],
    names: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    spec = t.get("chat") or {}
    snap = t.get("snapshot") or {}
    out = {
        "id": t["key"], "key": t["key"], "source": "chat", "type": spec.get("type", "table"),
        "title": t.get("title"), "question": t.get("question"), "ask": t.get("question"),
        "format": spec.get("format"), "x_type": spec.get("x_type"), "sql": t.get("sql"),
        "pinned_at": t.get("pinned_at"), "sources": [], "rows": [],
    }
    try:
        db, sql, used = chat_target(tenant, t["sql"], filter_ids)
        if db != t.get("database", db):
            raise ValueError("The query no longer reads the database it was pinned from.")
        out["sources"] = used
        out["rows"] = chat_rows(spec, tenantdb.query(db, dashboards.render(limited(sql), values)))
        out["live"] = True
    except Exception as exc:  # noqa: BLE001 — a pinned tile falls back to the rows read when it was pinned
        out["live"] = False
        out["rows"] = list(snap.get("rows") or [])
        out["sources"] = list(snap.get("sources") or [])
        out["snapshot_at"] = snap.get("at")
        out["notice"] = (
            f"Snapshot of {str(snap.get('at') or '')[:10]}: the query could not be read again "
            f"({str(exc).splitlines()[0][:160]})."
        )
    cols = _chat_columns(spec, out["rows"])
    if cols is not None:
        out["columns"] = cols
    out["source_labels"] = dashboards.label_sources(out["sources"], names or {})
    return out


def pin_chat(tenant: tenancy.Tenant, uid: str, dash_id: int, body: ChatPin) -> dict[str, Any]:
    """Pin a chat answer's visual to one of your own dashboards (see the section note). No model is called."""
    with _conn(dict_row) as c:
        _fetch(c, tenant, uid, dash_id, write=True)  # owner only, same organisation (404/403 before any query runs)
    conv = str(body.conversation_id)
    answer = chat_proof(tenant, uid, conv, body.sql)
    pack = dashboards.pack_for(tenant)
    fids = _filter_ids(pack)
    period = dashboards.default_period(pack)
    values = dashboards.filter_values(tenant, pack, period, {}, uid)
    values.update(dashboards.period_values(tenant, pack, period))
    try:
        db, sql, used = chat_target(tenant, answer["sql_code"], fids)
        rows = tenantdb.query(db, dashboards.render(limited(sql), values))
        columns = list(rows[0]) if rows else []
        spec = chat_spec(body.visual, body.title or "", columns, rows)
        mapped = chat_rows(spec, rows)
    except ValueError as exc:
        raise HTTPException(422, f"This visual cannot be pinned: {str(exc).splitlines()[0][:300]}") from exc
    now = datetime.now(UTC).isoformat(timespec="seconds")
    tile = {
        "source": "chat",
        "key": uuid.uuid4().hex[:12],
        "title": spec["title"],
        "question": " ".join(str(answer.get("question") or "").split())[:QUESTION_MAX] or None,
        "conversation_id": conv,
        "database": db,
        "sql": sql,
        "chat": spec,
        "type": spec["type"],
        "pinned_at": now,
        "snapshot": {"at": now, "rows": mapped[:SNAPSHOT_ROWS], "sources": used},
    }

    def fn(r: dict[str, Any]) -> tuple[str, bool, list[dict[str, Any]]]:
        if len(r["tiles"]) >= MAX_TILES:
            raise HTTPException(422, f"A dashboard holds at most {MAX_TILES} tiles.")
        return r["title"], r["shared"], [*r["tiles"], at_bottom(r["tiles"], tile, tile["type"])]

    out = change(tenant, uid, dash_id, fn)
    return {**out, "pinned": tile["key"]}


# ----------------------------------------------------------------------------------------------- API


class NewDashboard(BaseModel):
    title: str


class DashboardChange(BaseModel):
    title: str | None = None
    shared: bool | None = None
    order: list[str] | None = Field(
        None, description="Every tile key of the dashboard, in the new order"
    )
    layout: dict[str, dict[str, int]] | None = Field(
        None, description="Tile key → its place on the 12-column grid {x, y, w, h}; some or all tiles"
    )


class AddTile(BaseModel):
    source: Literal["pack", "ai", "forecast"]
    dashboard_id: str | None = None
    tile_id: str | None = None
    proposal_id: str | None = None
    spec_id: int | None = None
    kind: str | None = None
    horizon: int | None = None
    title: str | None = None


class AiTileRequest(BaseModel):
    question: str
    period: str | None = None
    division: str = "all"
    # every filter of the pack by id (division above is kept for older callers)
    filters: dict[str, str] = {}

    def chosen(self) -> dict[str, str]:
        return {**({"division": self.division} if self.division != "all" else {}), **self.filters}


def _title_or_422(raw: Any) -> str:
    try:
        return clean_title(raw)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/packs/tile-library")
async def tile_library(request: Request) -> dict[str, Any]:
    """Every tile of your organisation's dashboards, grouped by dashboard, to build your own from."""
    tenant = await run_in_threadpool(tenancy.require, request)
    return await run_in_threadpool(library, tenant)


@router.get("/packs/forecast-preview")
async def get_forecast_preview(
    request: Request, spec_id: int, kind: str, horizon: int | None = None
) -> dict[str, Any]:
    """A forecast widget with this prediction's latest approved forecast, to preview before adding it as a tile."""
    tenant = await run_in_threadpool(tenancy.require, request)
    await run_in_threadpool(_forecasts_in_scope, tenant, _uid(request))
    return await run_in_threadpool(forecast_preview, tenant, spec_id, kind, horizon)


@router.post("/packs/ai-tiles")
async def propose_ai_tile(body: AiTileRequest, request: Request) -> dict[str, Any]:
    """Ask a question: the AI writes one checked, read-only query on your organisation's data and shows its rows."""
    tenant = await run_in_threadpool(tenancy.require, request)
    return await run_in_threadpool(
        ai_tile,
        tenant,
        _uid(request),
        body.question,
        body.period,
        body.chosen(),
    )


class ComposePlan(BaseModel):
    title: str = Field(description="Dashboard title in business words, at most 6 words, no 'dashboard' or 'overview'")
    pack_tiles: list[str] = Field(description="Ids (dashboard/tile) of up to 6 existing tiles that answer the request, most important first")
    questions: list[str] = Field(description="Up to 3 questions for new tiles, only for parts no existing tile answers")


class Answer(BaseModel):
    question: str = Field(max_length=300)
    answer: str = Field(max_length=300)


class ComposeRequest(BaseModel):
    prompt: str
    period: str | None = None
    division: str = "all"
    filters: dict[str, str] = {}
    # the person's answers to the interview questions (POST /packs/custom-dashboards/interview), at most 3
    answers: list[Answer] = Field(default_factory=list, max_length=3)

    def chosen(self) -> dict[str, str]:
        return {**({"division": self.division} if self.division != "all" else {}), **self.filters}


COMPOSE_SYSTEM = """You plan a dashboard for {org}. {brief}
The person describes what it should show. Choose existing tiles from the list below that answer it (use their ids
exactly), and add a question for a new tile only for a part no existing tile answers. Prefer existing tiles. Put the
headline figures first when they fit. The title names the subject in plain business words.

Existing tiles (id: title):
{library}"""


class InterviewQuestion(BaseModel):
    question: str = Field(description="One short question, at most 16 words")
    options: list[str] = Field(description="2 to 4 short answers in the person's words, from the organisation's own measures, breakdowns and periods")
    multiple: bool = Field(description="True when more than one answer can apply")


class Interview(BaseModel):
    questions: list[InterviewQuestion] = Field(description="At most 3; none when the request is already precise")


INTERVIEW_PROMPT = Path(__file__).parent / "prompts" / "dashboard_interview.md"


@_budgeted
def interview(tenant: tenancy.Tenant, uid: str, prompt: str) -> dict[str, Any]:
    """A few questions that sharpen a dashboard request before it is composed (the person may skip them)."""
    from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output  # noqa: PLC0415

    from . import admin, library as lib_mod  # noqa: PLC0415

    lib_mod.require_tool(tenant.tenant_id, "dashboard_composer")
    prompt = " ".join(prompt.split())
    if len(prompt) < 5:
        raise HTTPException(422, "Describe what the dashboard should show.")
    pack = dashboards.pack_for(tenant)
    cat = dashboards.modules_catalog()
    fns = {f["id"]: f["label"] for f in cat["functions"]}
    mods = [m for m in cat["modules"] if m["id"] in (tenant.modules or ())]
    lines = [f"Organisation: {tenant.display_name}. {(tenant.domain_brief or '').strip()[:500]}",
             "Modules: " + "; ".join(f"{m['title']} ({m.get('description', '')})" for m in mods),
             "The person's business functions: " + (", ".join(fns.get(f, f) for f in admin.person_functions(tenant.tenant_id, uid)) or "not set"),
             "Filters: " + "; ".join(f"{f['label']} ({', '.join(o['label'] for o in dashboards._options(tenant, f)[:12])})"  # noqa: SLF001
                                     for f in pack.get("filters", [])),
             "Periods: " + ", ".join(p["label"] for p in dashboards.pack_periods(pack)),
             "Existing tiles: " + "; ".join(f"{t['title']}" for d in library(tenant)["dashboards"] for t in d["tiles"])[:3000],
             f"The request: {prompt}"]
    system = lib_mod.prompt_text(tenant.tenant_id, "platform/dashboard_interview", INTERVIEW_PROMPT.read_text())
    try:
        out = invoke_with_structured_output(get_llm_client(max_tokens=1024),
                                            [SystemMessage(content=system), HumanMessage(content="\n".join(lines))], Interview)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Interview: model unavailable: %s", exc)
        out = None
    qs = [] if out is None else [
        {"question": q.question.strip(), "options": [o.strip() for o in q.options if o.strip()][:4], "multiple": bool(q.multiple)}
        for q in out.questions if q.question.strip()][:3]
    return {"questions": qs, "available": out is not None}


@_budgeted
def compose(tenant: tenancy.Tenant, uid: str, prompt: str, period: str, filters: dict[str, str],
            answers: list[Answer] | None = None) -> dict[str, Any]:
    """A dashboard from one description (sharpened by the person's answers to the interview, if any): existing tiles
    where they fit, AI tiles (checked and run) for the rest."""
    from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output  # noqa: PLC0415

    from . import library as lib_mod  # noqa: PLC0415

    lib_mod.require_tool(tenant.tenant_id, "dashboard_composer")
    prompt = " ".join(prompt.split())
    if len(prompt) < 5:
        raise HTTPException(422, "Describe what the dashboard should show.")
    if len(prompt) > QUESTION_MAX:
        raise HTTPException(422, f"A description has at most {QUESTION_MAX} characters.")
    lib = library(tenant)
    ids = {f"{d['id']}/{t['tile_id']}": t["title"] for d in lib["dashboards"] for t in d["tiles"]}
    system = COMPOSE_SYSTEM.format(org=tenant.display_name, brief=(tenant.domain_brief or "").strip()[:600],
                                   library="\n".join(f"{k}: {v}" for k, v in ids.items()))
    brief = prompt
    clarified = [a for a in (answers or []) if a.answer.strip()]
    if clarified:
        brief += "\n\nThe person's answers to clarifying questions (follow them):\n" + "\n".join(
            f"- {a.question.strip()} → {a.answer.strip()}" for a in clarified)
    try:
        plan = invoke_with_structured_output(get_llm_client(max_tokens=1024),
                                             [SystemMessage(content=system), HumanMessage(content=brief)], ComposePlan)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Compose: model unavailable: %s", exc)
        plan = None
    if plan is None:
        raise HTTPException(503, "The AI model is not available right now. Try again, or start an empty dashboard.")
    picked = [i for i in dict.fromkeys(plan.pack_tiles) if i in ids][:6]
    questions = [q for q in plan.questions if q.strip()][:3]
    if not picked and not questions:
        questions = [prompt]
    try:
        title = clean_title(plan.title)
    except ValueError:
        title = clean_title(prompt[:60])
    dash = create(tenant, uid, title)
    did = int(dash["id"])
    added, skipped = 0, []
    for i in picked:
        d, t = i.split("/", 1)
        add_tile(tenant, uid, did, AddTile(source="pack", dashboard_id=d, tile_id=t))
        added += 1

    def ask(q: str) -> tuple[str, str | None, str | None]:
        try:
            return q, ai_tile(tenant, uid, q, period, filters, origin="dashboard_composer")["proposal_id"], None
        except HTTPException as exc:
            return q, None, str(exc.detail)

    with ThreadPoolExecutor(max_workers=3) as ex:
        for q, pid, err in ex.map(ask, questions):
            if pid:
                add_tile(tenant, uid, did, AddTile(source="ai", proposal_id=pid))
                added += 1
            else:
                skipped.append({"question": q, "reason": err})
    return {"id": did, "title": title, "added": added, "skipped": skipped}


@router.post("/packs/custom-dashboards/compose", status_code=201)
async def compose_custom(body: ComposeRequest, request: Request) -> dict[str, Any]:
    """Describe a dashboard: it is made from your organisation's tiles that fit, plus checked AI tiles for the rest."""
    tenant = await run_in_threadpool(tenancy.require, request)
    out = await run_in_threadpool(compose, tenant, _uid(request), body.prompt, body.period, body.chosen(), body.answers)
    _warm(tenant, out.get("id"))
    return out


def _warm(tenant: tenancy.Tenant, dash_id: Any) -> None:
    """Prepare the dashboard's tile analyses in the background (see refresh.warm_custom)."""
    from . import refresh  # noqa: PLC0415

    if isinstance(dash_id, int):
        try:
            refresh.warm_custom(tenant, dash_id)
        except Exception:  # noqa: BLE001 — warming is a convenience; the change itself stands
            logger.exception("warming dashboard %s could not start", dash_id)


class InterviewRequest(BaseModel):
    prompt: str = Field(max_length=QUESTION_MAX)


@router.post("/packs/custom-dashboards/interview")
async def interview_custom(body: InterviewRequest, request: Request) -> dict[str, Any]:
    """Before composing: up to three questions, with answer options from the organisation's own data, that sharpen
    the request (the person may answer or skip them)."""
    tenant = await run_in_threadpool(tenancy.require, request)
    return await run_in_threadpool(interview, tenant, _uid(request), body.prompt)


@router.get("/packs/custom-dashboards")
async def list_custom(request: Request) -> dict[str, Any]:
    """Your own dashboards and the ones people in your organisation shared."""
    tenant = await run_in_threadpool(tenancy.require, request)
    return await run_in_threadpool(list_mine, tenant, _uid(request))


@router.post("/packs/custom-dashboards", status_code=201)
async def create_custom(body: NewDashboard, request: Request) -> dict[str, Any]:
    """Start a new, empty dashboard of your own."""
    tenant = await run_in_threadpool(tenancy.require, request)
    return await run_in_threadpool(
        create, tenant, _uid(request), _title_or_422(body.title)
    )


@router.get("/packs/custom-dashboards/{dash_id}")
async def get_custom(
    dash_id: int,
    request: Request,
    period: str | None = None,
) -> dict[str, Any]:
    """One of your own (or a shared) dashboards with the rows of every tile, for a period and filters (each filter
    of the pack is a query parameter)."""
    tenant = await run_in_threadpool(tenancy.require, request)
    pack = await run_in_threadpool(dashboards.pack_or_widgets, tenant)
    return await run_in_threadpool(
        render_dashboard, tenant, _uid(request), dash_id, period, dashboards.filters_from(pack, request.query_params)
    )


@router.patch("/packs/custom-dashboards/{dash_id}")
async def change_custom(
    dash_id: int, body: DashboardChange, request: Request
) -> dict[str, Any]:
    """Rename, share or unshare, or reorder the tiles of one of your own dashboards."""
    tenant = await run_in_threadpool(tenancy.require, request)
    title = _title_or_422(body.title) if body.title is not None else None

    def fn(r: dict[str, Any]) -> tuple[str, bool, list[dict[str, Any]]]:
        tiles = r["tiles"]
        if body.order is not None:
            try:
                tiles = reorder(tiles, body.order)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
        if body.layout is not None:
            try:
                tiles = apply_layout(tiles, body.layout)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
        return (
            title or r["title"],
            r["shared"] if body.shared is None else body.shared,
            tiles,
        )

    out = await run_in_threadpool(change, tenant, _uid(request), dash_id, fn)
    if body.layout is not None:
        await run_in_threadpool(_sync_widgets, tenant, _uid(request), dash_id, out)
    return out


@router.delete("/packs/custom-dashboards/{dash_id}")
async def delete_custom(dash_id: int, request: Request) -> dict[str, Any]:
    """Delete one of your own dashboards."""
    tenant = await run_in_threadpool(tenancy.require, request)
    return await run_in_threadpool(remove, tenant, _uid(request), dash_id)


@router.post("/packs/custom-dashboards/{dash_id}/tiles")
async def add_custom_tile(
    dash_id: int, body: AddTile, request: Request
) -> dict[str, Any]:
    """Add a tile to one of your own dashboards: a tile of your organisation's pack, an approved forecast, or an AI
    tile you previewed."""
    tenant = await run_in_threadpool(tenancy.require, request)
    out = await run_in_threadpool(add_tile, tenant, _uid(request), dash_id, body)
    _warm(tenant, dash_id)
    return out


@router.post("/packs/custom-dashboards/{dash_id}/pins", status_code=201)
async def pin_from_chat(dash_id: int, body: ChatPin, request: Request) -> dict[str, Any]:
    """Pin a visual of one of your chat answers to one of your own dashboards. The tile keeps the query the chat ran
    for your question (checked against the server's own record of that run) and re-reads it read-only; no model is
    asked to write anything."""
    tenant = await run_in_threadpool(tenancy.require, request)
    out = await run_in_threadpool(pin_chat, tenant, _uid(request), dash_id, body)
    _warm(tenant, dash_id)
    return out


@router.delete("/packs/custom-dashboards/{dash_id}/tiles/{key}")
async def remove_custom_tile(
    dash_id: int, key: str, request: Request
) -> dict[str, Any]:
    """Remove a tile from one of your own dashboards."""
    tenant = await run_in_threadpool(tenancy.require, request)

    def fn(r: dict[str, Any]) -> tuple[str, bool, list[dict[str, Any]]]:
        if key not in {t["key"] for t in r["tiles"]}:
            raise HTTPException(404, "No such tile on this dashboard.")
        return r["title"], r["shared"], [t for t in r["tiles"] if t["key"] != key]

    out = await run_in_threadpool(change, tenant, _uid(request), dash_id, fn)
    await run_in_threadpool(_sync_widgets, tenant, _uid(request), dash_id, out)
    return out
