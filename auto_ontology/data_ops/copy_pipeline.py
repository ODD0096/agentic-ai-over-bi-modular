"""A source-to-warehouse pipeline an administrator builds in Admin → Data operations (owner, 20 Nov 2026: "really go
through it end to end"; 22 Nov 2026: incremental loads and schema changes).

A pipeline copies the tables a person picked from one of the organisation's source databases into a schema of its
warehouse. Per table it loads one of two ways:

* **full** — the target table is created again with the source's columns and filled with all its rows;
* **incremental** — only the rows whose cursor (a date, timestamp or ever-growing number) is at or after the last
  loaded value, less a look-back window for late corrections, merged into the target on the table's primary key
  (insert or update). Rows deleted in the source are not deleted by an incremental load: the reconciliation below then
  fails and the run is blocked until someone re-syncs the table (a full load of that table on the next run).

Before anything loads, the source's columns are compared with the schema recorded when the pipeline was defined (or
last approved). A removed column, a changed type or a changed key is a breaking change: the run is blocked without
loading. A new column follows the pipeline's policy — ``block`` until a person approves the schema, or ``add_columns``
(carried into the warehouse table and recorded). Approving the schema records the current one and re-syncs the tables
that changed.

Every run, in one warehouse transaction, then checks what was written against the whole source table:
``source_to_warehouse_count``, ``sum_<column>`` for every numeric column, and ``no_null_key``. A failed check rolls the
whole load back (``BLOCKED``); the cursors move only when a run commits. Every run is one append-only
``data_pipeline_run`` row (pipeline ``copy.<id>``) — Dagster (``orchestration/dagster``) runs it and its run id is the
batch; every person's action on a pipeline (re-sync, schema approval) is a ``data_pipeline_event`` row.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from auto_ontology.data_ops.db import connect
from auto_ontology.data_ops.etl import RUN_DDL
from auto_ontology.data_ops.reconcile import NUMERIC

DDL = """
CREATE TABLE IF NOT EXISTS data_pipeline (
    tenant_id text NOT NULL, pipeline_id text NOT NULL, name text NOT NULL, source_db text NOT NULL,
    tables jsonb NOT NULL, target_schema text NOT NULL, schedule text NOT NULL DEFAULT 'manual',
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), published_at timestamptz,
    PRIMARY KEY (tenant_id, pipeline_id));
ALTER TABLE data_pipeline ADD COLUMN IF NOT EXISTS modes jsonb NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE data_pipeline ADD COLUMN IF NOT EXISTS schema_snapshot jsonb;
ALTER TABLE data_pipeline ADD COLUMN IF NOT EXISTS schema_policy text NOT NULL DEFAULT 'block';
CREATE TABLE IF NOT EXISTS data_pipeline_state (
    tenant_id text NOT NULL, pipeline_id text NOT NULL, table_name text NOT NULL, watermark text,
    loaded_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, pipeline_id, table_name));
CREATE TABLE IF NOT EXISTS data_pipeline_event (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, pipeline_id text NOT NULL, at timestamptz NOT NULL DEFAULT now(),
    by_user text, action text NOT NULL, detail text);
"""
IDENT = re.compile(r"^[a-z][a-z0-9_]{0,62}$")
POLICIES = ("block", "add_columns")


def _ident(x: str, what: str) -> str:
    if not IDENT.match(x):
        raise ValueError(f"{what} must be lower case letters, digits and _ (got {x!r})")
    return x


def ensure() -> None:
    with connect("platform_store") as c:
        c.execute(DDL)
        c.execute(RUN_DDL)


def list_pipelines(tenant_id: str | None = None) -> list[dict[str, Any]]:
    ensure()
    with connect("platform_store") as c:
        if tenant_id is None:
            return c.execute(
                "SELECT * FROM data_pipeline ORDER BY tenant_id, pipeline_id"
            ).fetchall()
        return c.execute(
            "SELECT * FROM data_pipeline WHERE tenant_id = %s ORDER BY created_at",
            (tenant_id,),
        ).fetchall()


def get(tenant_id: str, pipeline_id: str) -> dict[str, Any]:
    ensure()
    with connect("platform_store") as c:
        row = c.execute(
            "SELECT * FROM data_pipeline WHERE tenant_id = %s AND pipeline_id = %s",
            (tenant_id, pipeline_id),
        ).fetchone()
    if not row:
        raise LookupError(f"No pipeline {pipeline_id}")
    return row


class UnsupportedSource(ValueError):
    """A connection whose type the pipeline cannot read rows from yet (only PostgreSQL)."""


def source_connect(db: str) -> Any:
    """A read-only connection to a source database: through its stored connection (any PostgreSQL server, with its own
    login), or the platform's own server when the database has no stored connection of its own."""
    import psycopg  # noqa: PLC0415
    from psycopg.rows import dict_row  # noqa: PLC0415

    from auto_ontology.server.connections import service  # noqa: PLC0415

    stored = service._stored_connection(db)  # noqa: SLF001
    if stored is None:
        return connect(db, read_only=True)
    if str(stored.get("type") or "postgresql") != "postgresql":
        raise UnsupportedSource(
            f"{db} is a {stored.get('type')} connection: the catalog reads it, but a pipeline can only "
            "copy rows from PostgreSQL so far"
        )
    return psycopg.connect(
        host=stored.get("host"),
        port=int(stored.get("port") or 5432),
        user=stored.get("user"),
        password=stored.get("password") or "",
        dbname=db,
        row_factory=dict_row,
        sslmode=str(stored.get("sslmode") or "prefer"),
        options="-c statement_timeout=120000 -c default_transaction_read_only=on",
    )


def _kind(data_type: str) -> str | None:
    """What a column can be as a cursor: a date, a timestamp, an integer, or nothing."""
    if data_type == "date":
        return "date"
    if data_type.startswith("timestamp"):
        return "timestamp"
    if data_type in ("integer", "bigint", "smallint"):
        return "integer"
    return None


def source_tables(db: str) -> dict[str, list[dict[str, Any]]]:
    """schema.table -> its columns (name, type, numeric, part of the primary key, cursor kind), as the source has them."""
    with source_connect(db) as c:
        cols = c.execute(
            """SELECT c.table_schema, c.table_name, c.column_name, c.data_type,
                      format_type(a.atttypid, a.atttypmod) AS full_type,
                      EXISTS (SELECT 1 FROM pg_index i WHERE i.indrelid = a.attrelid AND i.indisprimary
                                 AND a.attnum = ANY(i.indkey)) AS pk
                 FROM information_schema.columns c
                 JOIN pg_attribute a ON a.attrelid = format('%I.%I', c.table_schema, c.table_name)::regclass
                                    AND a.attname = c.column_name
                WHERE c.table_schema NOT IN ('pg_catalog', 'information_schema')
                ORDER BY c.table_schema, c.table_name, c.ordinal_position"""
        ).fetchall()
    out: dict[str, list[dict[str, Any]]] = {}
    for r in cols:
        out.setdefault(f"{r['table_schema']}.{r['table_name']}", []).append(
            {
                "name": r["column_name"],
                "type": r["full_type"],
                "numeric": r["data_type"] in NUMERIC,
                "pk": r["pk"],
                "cursor": _kind(r["data_type"]),
            }
        )
    return out


def _check_modes(
    tables: list[str], have: dict[str, list[dict[str, Any]]], modes: dict[str, Any]
) -> dict[str, Any]:
    """Each table's load: full, or incremental with a primary key, a cursor column and a look-back (days or units)."""
    out = {}
    for t in tables:
        m = (modes or {}).get(t) or {"mode": "full"}
        if m.get("mode", "full") == "full":
            out[t] = {"mode": "full"}
            continue
        if m.get("mode") != "incremental":
            raise ValueError(f"{t}: the load is full or incremental")
        cols = {c["name"]: c for c in have[t]}
        if not any(c["pk"] for c in cols.values()):
            raise ValueError(
                f"{t} has no primary key: an incremental load merges on it, so it can only be loaded in full"
            )
        cur = cols.get(m.get("cursor") or "")
        if cur is None or cur["cursor"] is None:
            raise ValueError(
                f"{t}: the cursor must be a date, timestamp or integer column of the table"
            )
        lookback = int(m.get("lookback", 3))
        if not 0 <= lookback <= 366:
            raise ValueError(f"{t}: the look-back is 0 to 366")
        out[t] = {
            "mode": "incremental",
            "cursor": cur["name"],
            "cursor_kind": cur["cursor"],
            "lookback": lookback,
        }
    return out


def create(
    tenant_id: str,
    name: str,
    source_db: str,
    tables: list[str],
    target_schema: str,
    actor: str,
    schedule: str = "manual",
    modes: dict[str, Any] | None = None,
    schema_policy: str = "block",
    warehouse: str | None = None,
) -> dict[str, Any]:
    """Define a pipeline (nothing runs yet): its tables, how each loads, and the source schema it expects.

    The target schema is the pipeline's own: a schema the warehouse already has (the ERP's, the planning model's) is
    refused unless another pipeline of this organisation loads into it, and no two tables land on one name there."""
    ensure()
    _ident(target_schema, "The target schema")
    if schedule not in ("manual", "daily"):
        raise ValueError("The schedule is manual or daily")
    if schema_policy not in POLICIES:
        raise ValueError("The schema policy is block or add_columns")
    have = source_tables(source_db)
    missing = [t for t in tables if t not in have]
    if not tables or missing:
        raise ValueError(
            f"Pick tables of {source_db}"
            + (f": {', '.join(missing)} not found" if missing else "")
        )
    checked = _check_modes(tables, have, modes or {})
    names = [t.split(".")[1] for t in tables]
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        raise ValueError(
            f"Two tables would both load as {', '.join(twice)}: pick one, or a pipeline each"
        )
    with connect("platform_store") as c:
        siblings = c.execute(
            "SELECT pipeline_id, tables FROM data_pipeline WHERE tenant_id = %s AND target_schema = %s",
            (tenant_id, target_schema),
        ).fetchall()
    taken = {t.split(".")[1]: r["pipeline_id"] for r in siblings for t in r["tables"]}
    clash = sorted(n for n in names if n in taken)
    if clash:
        raise ValueError(
            f"{target_schema} already gets {', '.join(clash)} from pipeline {taken[clash[0]]}: pick another schema"
        )
    if warehouse and not siblings:
        with connect(warehouse, read_only=True) as w:
            if w.execute(
                "SELECT 1 FROM pg_namespace WHERE nspname = %s", (target_schema,)
            ).fetchone():
                raise ValueError(
                    f"The warehouse already has a schema {target_schema} that no pipeline loads: pick a new name, "
                    "so a pipeline never overwrites tables it did not create"
                )
    pid = _ident(
        re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:40]
        or f"p_{uuid.uuid4().hex[:6]}",
        "The name",
    )
    with connect("platform_store") as c:
        if c.execute(
            "SELECT 1 FROM data_pipeline WHERE tenant_id = %s AND pipeline_id = %s",
            (tenant_id, pid),
        ).fetchone():
            raise ValueError(f"A pipeline called {pid} exists already")
        c.execute(
            "INSERT INTO data_pipeline (tenant_id, pipeline_id, name, source_db, tables, target_schema, schedule, "
            "created_by, modes, schema_snapshot, schema_policy) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                tenant_id,
                pid,
                name.strip(),
                source_db,
                json.dumps(sorted(tables)),
                target_schema,
                schedule,
                actor,
                json.dumps(checked),
                json.dumps({t: have[t] for t in tables}),
                schema_policy,
            ),
        )
        # a pipeline made again under a removed one's name starts without its cursors
        c.execute(
            "DELETE FROM data_pipeline_state WHERE tenant_id = %s AND pipeline_id = %s",
            (tenant_id, pid),
        )
    return get(tenant_id, pid)


def mapping(p: dict[str, Any]) -> list[dict[str, Any]]:
    """Each source table and column with where it lands in the warehouse (the same name and type: a 1:1 copy)."""
    have = source_tables(p["source_db"])
    out = []
    for t in p["tables"]:
        name = t.split(".")[1]
        for col in have.get(t, []):
            out.append(
                {
                    "source": f"{t}.{col['name']}",
                    "target": f"{p['target_schema']}.{name}.{col['name']}",
                    "type": col["type"],
                    "key": col["pk"],
                    "checked": "sum"
                    if col["numeric"]
                    else ("not empty" if col["pk"] else None),
                }
            )
    return out


def schema_diff(
    p: dict[str, Any], have: dict[str, list[dict[str, Any]]]
) -> dict[str, dict[str, Any]]:
    """Per table, how the source differs from the recorded schema: columns added, removed, retyped, a changed key."""
    snap = p.get("schema_snapshot") or {}
    out = {}
    for t in p["tables"]:
        if t not in snap:
            continue  # defined before schemas were recorded: nothing to compare with
        old = {c["name"]: c for c in snap[t]}
        new = {c["name"]: c for c in have.get(t, [])}
        d = {
            "missing_table": t not in have,
            "added": [n for n in new if n not in old],
            "removed": [n for n in old if n not in new] if t in have else [],
            "retyped": [
                f"{n}: {old[n]['type']} → {new[n]['type']}"
                for n in new
                if n in old and new[n]["type"] != old[n]["type"]
            ],
            "key_changed": t in have
            and sorted(n for n in new if new[n]["pk"])
            != sorted(n for n in old if old[n]["pk"]),
        }
        if (
            d["missing_table"]
            or d["added"]
            or d["removed"]
            or d["retyped"]
            or d["key_changed"]
        ):
            out[t] = d
    return out


def breaking(diff: dict[str, dict[str, Any]], policy: str) -> list[str]:
    """What stops a run, in words: anything but added columns, and added columns too under the policy "block"."""
    why = []
    for t, d in diff.items():
        if d["missing_table"]:
            why.append(f"{t}: the table is gone")
            continue
        if d["removed"]:
            why.append(f"{t}: columns removed ({', '.join(d['removed'])})")
        if d["retyped"]:
            why.append(f"{t}: types changed ({'; '.join(d['retyped'])})")
        if d["key_changed"]:
            why.append(f"{t}: the primary key changed")
        if d["added"] and policy == "block":
            why.append(
                f"{t}: new columns waiting for approval ({', '.join(d['added'])})"
            )
    return why


def watermarks(tenant_id: str, pipeline_id: str) -> dict[str, dict[str, Any]]:
    ensure()
    with connect("platform_store") as c:
        return {
            r["table_name"]: r
            for r in c.execute(
                "SELECT table_name, watermark, loaded_at FROM data_pipeline_state WHERE tenant_id = %s AND pipeline_id = %s",
                (tenant_id, pipeline_id),
            ).fetchall()
        }


def events(tenant_id: str, pipeline_id: str) -> list[dict[str, Any]]:
    ensure()
    with connect("platform_store") as c:
        return c.execute(
            "SELECT at, by_user, action, detail FROM data_pipeline_event WHERE tenant_id = %s AND "
            "pipeline_id = %s ORDER BY at DESC",
            (tenant_id, pipeline_id),
        ).fetchall()


def _event(
    c: Any,
    tenant_id: str,
    pipeline_id: str,
    by_user: str | None,
    action: str,
    detail: str,
) -> None:
    c.execute(
        "INSERT INTO data_pipeline_event (tenant_id, pipeline_id, by_user, action, detail) VALUES (%s, %s, %s, %s, %s)",
        (tenant_id, pipeline_id, by_user, action, detail),
    )


def resync(
    tenant_id: str, pipeline_id: str, table: str, by_user: str, reason: str
) -> None:
    """Load one table in full on the next run (its cursor is forgotten)."""
    p = get(tenant_id, pipeline_id)
    if table not in p["tables"]:
        raise LookupError(f"{table} is not a table of this pipeline")
    if len((reason or "").strip()) < 8:
        raise ValueError("Give a reason (at least 8 characters).")
    with connect("platform_store") as c:
        c.execute(
            "DELETE FROM data_pipeline_state WHERE tenant_id = %s AND pipeline_id = %s AND table_name = %s",
            (tenant_id, pipeline_id, table),
        )
        _event(
            c, tenant_id, pipeline_id, by_user, "re-sync", f"{table}: {reason.strip()}"
        )


def approve_schema(
    tenant_id: str, pipeline_id: str, by_user: str, reason: str
) -> dict[str, Any]:
    """Record the source's current schema as the expected one; the tables that changed load in full on the next run.
    An incremental table whose key or cursor is gone becomes a full load."""
    if len((reason or "").strip()) < 8:
        raise ValueError("Give a reason (at least 8 characters).")
    p = get(tenant_id, pipeline_id)
    have = source_tables(p["source_db"])
    diff = schema_diff(p, have)
    if not diff:
        raise ValueError("The source's schema has not changed.")
    gone = [t for t, d in diff.items() if d["missing_table"]]
    if gone:
        raise ValueError(
            f"{', '.join(gone)} no longer exists in the source: define a new pipeline without it."
        )
    modes = dict(p.get("modes") or {})
    for t in diff:
        m = modes.get(t) or {}
        cols = {c["name"]: c for c in have[t]}
        if m.get("mode") == "incremental" and (
            not any(c["pk"] for c in cols.values())
            or (cols.get(m.get("cursor")) or {}).get("cursor") is None
        ):
            modes[t] = {"mode": "full"}
    snap = {**(p.get("schema_snapshot") or {}), **{t: have[t] for t in p["tables"]}}
    with connect("platform_store") as c:
        c.execute(
            "UPDATE data_pipeline SET schema_snapshot = %s, modes = %s WHERE tenant_id = %s AND pipeline_id = %s",
            (json.dumps(snap), json.dumps(modes), tenant_id, pipeline_id),
        )
        c.execute(
            "DELETE FROM data_pipeline_state WHERE tenant_id = %s AND pipeline_id = %s AND table_name = ANY(%s)",
            (tenant_id, pipeline_id, list(diff)),
        )
        _event(
            c,
            tenant_id,
            pipeline_id,
            by_user,
            "schema approved",
            f"{'; '.join(breaking(diff, 'block'))} — {reason.strip()}",
        )
    return diff


def _record(
    tenant_id: str,
    pipeline_id: str,
    batch: str | None,
    status: str,
    counts: dict[str, Any],
    checks: dict[str, Any],
    started: datetime,
) -> str:
    run_id = f"run-{uuid.uuid4().hex[:12]}"
    with connect("platform_store") as store:
        store.execute(RUN_DDL)
        store.execute(
            """INSERT INTO data_pipeline_run (tenant_id, run_id, pipeline, pipeline_version, batch_id, status, counts,
                   checks, provenance_tier, started_at)
               VALUES (%s, %s, %s, 'copy-2', %s, %s, %s, %s, 'SOURCE_COPY', %s)""",
            (
                tenant_id,
                run_id,
                f"copy.{pipeline_id}",
                batch or run_id,
                status,
                json.dumps(counts),
                json.dumps(checks, default=str),
                started,
            ),
        )
    return run_id


def _q(name: str) -> str:
    """A quoted SQL identifier; a double quote inside the name is doubled, so a source's column or table name can never
    end the identifier (the names come from the customer's own source catalogue)."""
    return '"' + str(name).replace('"', '""') + '"'


FLOATS = ("real", "double precision")
LOAD_TIMEOUT = "1h"  # a load is one COPY per table: the connections' two-minute default would fail large tables


def _same(a: str | None, b: str | None, floating: bool) -> bool:
    """Two sums agree: exactly, or for a floating-point column within a relative 1e-9 (summation order differs)."""
    a, b = a or "0", b or "0"
    if not floating:
        return a == b
    x, y = float(a), float(b)
    return abs(x - y) <= 1e-9 * max(1.0, abs(x), abs(y))


def _lock_key(tenant_id: str, pipeline_id: str) -> int:
    return int.from_bytes(
        hashlib.sha256(f"copy:{tenant_id}:{pipeline_id}".encode()).digest()[:8],
        "big",
        signed=True,
    )


def run(
    tenant_id: str, warehouse: str, pipeline_id: str, batch: str | None = None
) -> dict[str, Any]:
    """Load the pipeline's tables into the warehouse, check them, commit or roll back, and record the run. One run of a
    pipeline at a time: a second one, while the first is running, is recorded as failed and changes nothing."""
    p = get(tenant_id, pipeline_id)
    started = datetime.now(timezone.utc)
    key = _lock_key(tenant_id, pipeline_id)
    with connect("platform_store") as lock:
        lock.autocommit = True
        if not lock.execute("SELECT pg_try_advisory_lock(%s) AS ok", (key,)).fetchone()[
            "ok"
        ]:
            msg = "another run of this pipeline is in progress; this one did nothing"
            _record(
                tenant_id, pipeline_id, batch, "FAILED", {}, {"error": msg}, started
            )
            raise RuntimeError(msg)
        try:
            return _run(p, tenant_id, warehouse, pipeline_id, batch, started)
        finally:
            lock.execute("SELECT pg_advisory_unlock(%s)", (key,))


def _run(
    p: dict[str, Any],
    tenant_id: str,
    warehouse: str,
    pipeline_id: str,
    batch: str | None,
    started: datetime,
) -> dict[str, Any]:
    try:
        have = source_tables(
            p["source_db"]
        )  # an unreachable source is a failed run, recorded like any other
    except Exception as exc:  # noqa: BLE001
        error = f"the source could not be read: {str(exc).splitlines()[0][:400]}"
        _record(tenant_id, pipeline_id, batch, "FAILED", {}, {"error": error}, started)
        raise RuntimeError(error) from exc
    schema = _ident(p["target_schema"], "The target schema")
    diff = schema_diff(p, have)
    stop = breaking(diff, p.get("schema_policy") or "block")
    if stop:
        # nothing loads on a schema the pipeline does not expect: the run says why; a person approves or fixes it
        checks = {
            "schema": {
                t: {
                    "ok": False,
                    "source": "; ".join(w for w in stop if w.startswith(f"{t}:")),
                    "warehouse": "the approved schema",
                }
                for t in diff
                if any(w.startswith(f"{t}:") for w in stop)
            }
        }
        run_id = _record(tenant_id, pipeline_id, batch, "BLOCKED", {}, checks, started)
        return {
            "run_id": run_id,
            "status": "BLOCKED",
            "counts": {},
            "checks": checks,
            "schema": stop,
        }
    modes = p.get("modes") or {}
    state = watermarks(tenant_id, pipeline_id)
    counts: dict[str, int] = {}
    checks: dict[str, dict[str, Any]] = {}
    load: dict[str, dict[str, Any]] = {}
    new_marks: dict[str, str | None] = {}
    status, error = "SUCCEEDED", None
    try:
        with source_connect(p["source_db"]) as src, connect(warehouse) as wh:
            # one consistent picture of the source for the whole run: what is copied, counted and summed, and the
            # cursor recorded, all come from the same snapshot
            src.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            src.execute(f"SET LOCAL statement_timeout = '{LOAD_TIMEOUT}'")
            wh.execute(f"SET LOCAL statement_timeout = '{LOAD_TIMEOUT}'")
            wh.execute(f"CREATE SCHEMA IF NOT EXISTS {_q(schema)}")
            for t in p["tables"]:
                s_schema, name = t.split(".")
                cols = have[t]
                keys = [c["name"] for c in cols if c["pk"]]
                floating = {c["name"] for c in cols if c["type"] in FLOATS}
                target, source = (
                    f"{_q(schema)}.{_q(name)}",
                    f"{_q(s_schema)}.{_q(name)}",
                )
                names = ", ".join(_q(c["name"]) for c in cols)
                m = modes.get(t) or {"mode": "full"}
                exists = wh.execute(
                    "SELECT to_regclass(%s) AS r", (target,)
                ).fetchone()["r"]
                mark = (state.get(t) or {}).get("watermark")
                if (
                    m.get("mode") == "incremental"
                    and mark is not None
                    and exists is not None
                ):
                    for col in (diff.get(t) or {}).get(
                        "added", []
                    ):  # policy add_columns: carry the new column
                        typ = next(c["type"] for c in cols if c["name"] == col)
                        wh.execute(
                            f"ALTER TABLE {target} ADD COLUMN IF NOT EXISTS {_q(col)} {typ}"
                        )
                    cur, kind, back = (
                        m["cursor"],
                        m["cursor_kind"],
                        int(m.get("lookback", 3)),
                    )
                    where = (
                        f"{_q(cur)} >= %s::date - %s::int"
                        if kind == "date"
                        else f"{_q(cur)} >= %s::timestamptz - make_interval(days => %s::int)"
                        if kind == "timestamp"
                        else f"{_q(cur)} >= %s::bigint - %s::int"
                    )
                    wh.execute(f"CREATE TEMP TABLE stg (LIKE {target}) ON COMMIT DROP")
                    with (
                        src.cursor().copy(
                            f"COPY (SELECT {names} FROM {source} WHERE {where}) TO STDOUT",
                            (mark, back),
                        ) as out,
                        wh.cursor().copy(f"COPY stg ({names}) FROM STDIN") as into,
                    ):
                        for block in out:
                            into.write(block)
                    staged = wh.execute("SELECT count(*) AS n FROM stg").fetchone()["n"]
                    sets = ", ".join(
                        f"{_q(c['name'])} = EXCLUDED.{_q(c['name'])}"
                        for c in cols
                        if not c["pk"]
                    )
                    wh.execute(
                        f"INSERT INTO {target} ({names}) SELECT {names} FROM stg ON CONFLICT "
                        f"({', '.join(_q(k) for k in keys)}) "
                        + (f"DO UPDATE SET {sets}" if sets else "DO NOTHING")
                    )
                    wh.execute("DROP TABLE stg")
                    load[t] = {
                        "mode": "incremental",
                        "since": mark,
                        "lookback": back,
                        "rows_loaded": staged,
                    }
                    checked = target
                else:
                    # a full load fills a new table beside the live one and swaps it in at the end: the live table is
                    # only locked for the swap, and dashboards keep reading it while the copy runs
                    loading = f"{_q(schema)}.{_q(name + '__loading')}"
                    wh.execute(f"DROP TABLE IF EXISTS {loading}")
                    pk = (
                        f", CONSTRAINT {_q(f'{name}_pk_{uuid.uuid4().hex[:8]}')} PRIMARY KEY "
                        f"({', '.join(_q(k) for k in keys)})"
                        if keys
                        else ""
                    )
                    wh.execute(
                        f"CREATE TABLE {loading} ("
                        + ", ".join(f"{_q(c['name'])} {c['type']}" for c in cols)
                        + pk
                        + ")"
                    )
                    with (
                        src.cursor().copy(
                            f"COPY (SELECT {names} FROM {source}) TO STDOUT"
                        ) as out,
                        wh.cursor().copy(
                            f"COPY {loading} ({names}) FROM STDIN"
                        ) as into,
                    ):
                        for block in out:
                            into.write(block)
                    n = wh.execute(f"SELECT count(*) AS n FROM {loading}").fetchone()[
                        "n"
                    ]
                    load[t] = {
                        "mode": "full"
                        if m.get("mode") != "incremental"
                        else "full (first load or re-sync)",
                        "rows_loaded": n,
                    }
                    checked = loading
                if m.get("mode") == "incremental":
                    new_marks[t] = src.execute(
                        f"SELECT max({_q(m['cursor'])})::text AS w FROM {source}"
                    ).fetchone()["w"]
                # the reconciliation is over the whole table, whichever way it loaded
                nums = [c["name"] for c in cols if c["numeric"]]
                sums = "".join(f", sum({_q(c)})::text AS {_q('s_' + c)}" for c in nums)
                a = src.execute(
                    f"SELECT count(*)::text AS n{sums} FROM {source}"
                ).fetchone()
                b = wh.execute(
                    f"SELECT count(*)::text AS n{sums} FROM {checked}"
                ).fetchone()
                tc: dict[str, Any] = {
                    "source_to_warehouse_count": {
                        "ok": a["n"] == b["n"],
                        "source": int(a["n"]),
                        "warehouse": int(b["n"]),
                    }
                }
                for c in nums:
                    tc[f"sum_{c}"] = {
                        "ok": _same(a[f"s_{c}"], b[f"s_{c}"], c in floating),
                        "source": a[f"s_{c}"] or "0",
                        "warehouse": b[f"s_{c}"] or "0",
                    }
                if keys:
                    empty = src.execute(
                        f"SELECT count(*) AS n FROM {source} WHERE "
                        + " OR ".join(f"{_q(k)} IS NULL" for k in keys)
                    ).fetchone()["n"]
                    tc["no_null_key"] = {
                        "ok": empty == 0,
                        "source": int(empty),
                        "warehouse": None,
                    }
                if (
                    checked != target
                ):  # the full load passed or not: swap it in now (rolled back below if not)
                    wh.execute(f"DROP TABLE IF EXISTS {target}")
                    wh.execute(f"ALTER TABLE {checked} RENAME TO {_q(name)}")
                counts[f"{schema}.{name}"] = int(b["n"])
                checks[f"{schema}.{name}"] = tc
            if not all(x["ok"] for tc in checks.values() for x in tc.values()):
                status = "BLOCKED"
                wh.rollback()  # nothing half-loaded stays, and the cursors do not move
            else:
                role = f"ro_{warehouse}"  # the organisation's read-only role reads the new tables like the rest
                if wh.execute(
                    "SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)
                ).fetchone():
                    wh.execute(f"GRANT USAGE ON SCHEMA {_q(schema)} TO {_q(role)}")
                    wh.execute(
                        f"GRANT SELECT ON ALL TABLES IN SCHEMA {_q(schema)} TO {_q(role)}"
                    )
    except Exception as exc:  # noqa: BLE001 — recorded as a failed run, then raised for the orchestrator
        status, error = "FAILED", str(exc).splitlines()[0][:500]
    if status == "SUCCEEDED":
        added = {t: d["added"] for t, d in diff.items() if d["added"]}
        with connect("platform_store") as c:
            for t, w in new_marks.items():
                c.execute(
                    """INSERT INTO data_pipeline_state (tenant_id, pipeline_id, table_name, watermark) VALUES
                             (%s, %s, %s, %s) ON CONFLICT (tenant_id, pipeline_id, table_name)
                             DO UPDATE SET watermark = EXCLUDED.watermark, loaded_at = now()""",
                    (tenant_id, pipeline_id, t, w),
                )
            if added:  # policy add_columns: the new columns are part of the expected schema from now on
                snap = {
                    **(p.get("schema_snapshot") or {}),
                    **{t: have[t] for t in added},
                }
                c.execute(
                    "UPDATE data_pipeline SET schema_snapshot = %s WHERE tenant_id = %s AND pipeline_id = %s",
                    (json.dumps(snap), tenant_id, pipeline_id),
                )
                _event(
                    c,
                    tenant_id,
                    pipeline_id,
                    None,
                    "columns added",
                    "; ".join(f"{t}: {', '.join(cs)}" for t, cs in added.items()),
                )
    record = {"error": error} if error else {**checks, "load": load}
    run_id = _record(tenant_id, pipeline_id, batch, status, counts, record, started)
    if error:
        raise RuntimeError(error)
    return {
        "run_id": run_id,
        "status": status,
        "counts": counts,
        "checks": checks,
        "load": load,
    }


def mark_published(tenant_id: str, pipeline_id: str) -> None:
    with connect("platform_store") as c:
        c.execute(
            "UPDATE data_pipeline SET published_at = now() WHERE tenant_id = %s AND pipeline_id = %s",
            (tenant_id, pipeline_id),
        )
