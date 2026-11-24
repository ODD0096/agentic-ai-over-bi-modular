"""Read-only SQL for the harness: a parser allow-list, then execution in a READ ONLY transaction that is always
rolled back, with server-side statement, lock and idle timeouts.

Why not only ``packs.tenantdb.guard``: it is a keyword deny-list and ``\\b`` does not match after ``_``, so
``pg_terminate_backend``, ``set_config``, ``pg_advisory_lock``, ``pg_create_logical_replication_slot``, ``nextval``
and ``SELECT … INTO`` pass it (Gate D0 review, 00-current-state §9). The regex still runs here as a second layer.
"""

from __future__ import annotations

import functools
import os
import re
import time
from typing import Any

import sqlglot
from sqlglot import exp

_FORBIDDEN_NODES: tuple[type[exp.Expression], ...] = tuple(
    getattr(exp, name)
    for name in (
        "Insert",
        "Update",
        "Delete",
        "Merge",
        "Create",
        "Drop",
        "Alter",
        "Command",
        "Copy",
        "Into",
        "Lock",
        "Grant",
        "Revoke",
        "TruncateTable",
        "Set",
        "Transaction",
        "Commit",
        "Rollback",
        "LoadData",
        "Use",
        "Pragma",
    )
    if hasattr(exp, name)
)

# Functions sqlglot does not know arrive as ``exp.Anonymous``; only these may run.
_ALLOWED_UNKNOWN_FUNCTIONS = frozenset(
    {
        "date_part",
        "to_date",
        "to_number",
        "to_timestamp",
        "make_date",
        "age",
        "justify_days",
        "width_bucket",
        "percentile_cont",
        "percentile_disc",
        "mode",
        "regr_slope",
        "regr_intercept",
        "corr",
        "covar_pop",
        "covar_samp",
        "nullif",
        "greatest",
        "least",
        "concat_ws",
        "initcap",
        "split_part",
        "btrim",
        "ltrim",
        "rtrim",
        "lpad",
        "rpad",
        "date",
        "isfinite",
        "sign",
        "trunc",
        "div",
        "mod",
        "abs",
        "ceil",
        "ceiling",
        "floor",
        "round",
        "sqrt",
        "power",
        "exp",
        "ln",
        "log",
        "first_value",
        "last_value",
        "nth_value",
        "lag",
        "lead",
        "ntile",
        "cume_dist",
        "percent_rank",
        "dense_rank",
        "rank",
        "row_number",
        "bool_and",
        "bool_or",
        "every",
        "array_agg",
        "jsonb_build_object",
        "json_build_object",
        "jsonb_agg",
        "json_agg",
        # pure JSON constructors, no side effects: a tile's evidence (the calculation and the lines it came from)
        "jsonb_build_array",
        "jsonb_object_agg",
    }
)
# Never, whatever sqlglot calls them: side effects, session state, locks, server admin, file system, nested SQL.
_DENIED_FUNCTION = re.compile(
    r"^(pg_|lo_|dblink|set_config|current_(?!date$|time$|timestamp$)|nextval|setval|currval|lastval|txid_|query_to_xml|"
    r"table_to_xml|cursor_to_xml|schema_to_xml|database_to_xml|xpath|has_\w+_privilege|version$|inet_server|"
    r"inet_client|current_user$|session_user$|current_database$|current_schema)",
    re.I,
)
_SYSTEM_SCHEMAS = frozenset({"pg_catalog", "information_schema", "pg_toast"})


class UnsafeSql(ValueError):
    """The statement is not one plain read-only query."""


def _function_name(node: exp.Func) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.name or "")
    return node.sql_name() or type(node).__name__


_IDENTITY_WORDS = frozenset(
    {
        "user",
        "current_role",
        "current_user",
        "session_user",
        "current_catalog",
        "current_schema",
    }
)
MAX_ROW_BYTES = 256 * 1024
MAX_RESULT_BYTES = 5 * 1024 * 1024
# The planner's estimate for the whole statement (EXPLAIN total cost, Postgres cost units). A query estimated above it
# is refused before it runs: "count(*) FROM generate_series(1, 1e9)" or a cross join of large tables would hold the
# warehouse's CPU and memory up to the timeout (review, 19 Nov 2026). Demo warehouse queries cost under 10,000.
MAX_PLAN_COST = float(os.environ.get("AO_SQL_MAX_PLAN_COST", "5000000"))


class QueryTooHeavy(UnsafeSql):
    """The planner estimates the query far above what one chat question may cost the warehouse."""


def _check_tree(root: exp.Expression) -> None:
    for node in root.walk():
        if isinstance(node, _FORBIDDEN_NODES):
            raise UnsafeSql(f"{type(node).__name__} is not allowed")
        if isinstance(node, exp.Func):
            name = _function_name(node)
            # a function named with its schema (evil.abs(1), "public"."abs"(1)) is not the built-in the allow-list
            # means: any schema could hold a function of that name, so only the unqualified built-ins are called
            if isinstance(node.parent, exp.Dot) and node.parent.expression is node:
                raise UnsafeSql(f"function {name} may not be called with a schema name")
            if _DENIED_FUNCTION.match(name):
                raise UnsafeSql(f"function {name} is not allowed")
            if (
                isinstance(node, exp.Anonymous)
                and name.lower() not in _ALLOWED_UNKNOWN_FUNCTIONS
            ):
                raise UnsafeSql(f"function {name} is not on the allow-list")
        if isinstance(node, exp.GenerateSeries):
            _check_series_size(node)
        if isinstance(node, (exp.Cast, exp.TryCast)):
            target = (
                node.to.sql(dialect="postgres", copy=False).lower()
                if node.to is not None
                else ""
            )
            last = target.replace('"', "").split(".")[-1].strip()
            if (
                last.startswith("reg")
                or "pg_catalog" in target
                or isinstance(node.to, exp.ObjectIdentifier)
            ):
                raise UnsafeSql(
                    "casts to object identifiers (regclass, regrole, …) are not allowed"
                )
        if isinstance(node, exp.Column) and not node.table:
            ident = node.this
            if (
                isinstance(ident, exp.Identifier)
                and not ident.quoted
                and ident.name.lower() in _IDENTITY_WORDS
            ):
                raise UnsafeSql(f"{ident.name} is not allowed")
        if isinstance(node, exp.Table):
            schema = (node.db or "").lower()
            name = (node.name or "").lower()
            if schema in _SYSTEM_SCHEMAS or name.startswith("pg_"):
                raise UnsafeSql("system catalogs are not readable here")


MAX_SERIES_VALUES = 1_000_000


def _number(node: Any) -> float | None:
    if isinstance(node, exp.Neg):
        inner = _number(node.this)
        return None if inner is None else -inner
    if isinstance(node, exp.Literal) and not node.is_string:
        try:
            return float(node.this)
        except ValueError:
            return None
    return None


def _check_series_size(node: exp.Expression) -> None:
    """generate_series with number bounds yields at most MAX_SERIES_VALUES values. The planner estimates a numeric
    series (1, 1e9) as a thousand rows, so the plan-cost limit alone would let it through."""
    start, end = _number(node.args.get("start")), _number(node.args.get("end"))
    step = _number(node.args.get("step")) if node.args.get("step") is not None else 1.0
    if start is None or end is None or not step:
        return
    if abs(end - start) / abs(step) > MAX_SERIES_VALUES:
        raise UnsafeSql(f"generate_series may produce at most {MAX_SERIES_VALUES:,} values")


def _parse_one(text: str) -> exp.Query:
    try:
        statements = [s for s in sqlglot.parse(text, read="postgres") if s is not None]
    except sqlglot.errors.ParseError as exc:
        raise UnsafeSql("could not be parsed as PostgreSQL") from exc
    if len(statements) != 1:
        raise UnsafeSql("exactly one statement is allowed")
    root = statements[0]
    if not isinstance(root, exp.Query):
        raise UnsafeSql("only SELECT / WITH queries are allowed")
    return root


@functools.lru_cache(maxsize=4096)
def check_read_only(sql: str) -> str:
    """The SQL to execute if *sql* is exactly one read-only query on ordinary tables; else :class:`UnsafeSql`.

    What is returned — and what must be executed — is the query **regenerated from the checked syntax tree**, without
    comments, never the caller's text: a comment or quoting trick that parses differently elsewhere cannot smuggle
    anything past the check (Loop B review P0-1). The regenerated text is parsed and checked again.

    Kept per text (a pure function of it; a refusal raises and is not kept): the dashboards send the same tile SQL
    again and again, and parsing and regenerating it cost ~300 ms a query, far more than running it.
    """
    from auto_ontology.server.packs.tenantdb import guard  # noqa: PLC0415 — the existing guard, kept as layer two

    text = (sql or "").strip()
    if not text or len(text) > 20_000:
        raise UnsafeSql("empty or too long")
    root = _parse_one(text)
    _check_tree(root)
    # copy=False: the trees are not used after they are written out (a copy was most of the check's time)
    regenerated = root.sql(dialect="postgres", copy=False, comments=False)
    again = _parse_one(regenerated)
    _check_tree(again)
    if again.sql(dialect="postgres", copy=False, comments=False) != regenerated:
        raise UnsafeSql("query does not round-trip")
    try:
        guard(
            regenerated
        )  # for its refusal only; its output (regex comment stripping) is never executed
    except ValueError as exc:
        raise UnsafeSql(str(exc)) from exc
    return regenerated


def referenced_tables(sql: str, dialect: str = "postgres") -> list[tuple[str, str, str]]:
    """(catalog, schema, table) of every real table *sql* reads, lower-case; CTE names and derived tables left out.

    An unqualified table has schema ``""``. Raises :class:`UnsafeSql` when the text does not parse.
    """
    try:
        statements = [s for s in sqlglot.parse(sql or "", read=dialect or None) if s is not None]
    except sqlglot.errors.ParseError as exc:
        raise UnsafeSql(f"could not be parsed as {dialect or 'SQL'}") from exc
    out: list[tuple[str, str, str]] = []
    for root in statements:
        ctes = {c.alias_or_name.lower() for c in root.find_all(exp.CTE)}
        for t in root.find_all(exp.Table):
            if not isinstance(t.this, exp.Identifier):
                continue  # a table function (generate_series, unnest …) reads no stored table
            name = (t.name or "").lower()
            schema = (t.db or "").lower()
            if not schema and name in ctes:
                continue
            out.append(((t.catalog or "").lower(), schema, name))
    return out


def drop_source_databases(sql: str, *, allowed: frozenset[str] | set[str], dialect: str = "postgres") -> str:
    """Read a source table from the warehouse's copy of its schema.

    The catalogue names a table after the source database it was loaded from (``corvane_erp_finance.erp_fin.budget_code``)
    while the warehouse holds the schema itself (``erp_fin.budget_code``). A model that copies the catalogue's name
    gets a cross-database reference no engine runs. When the schema is one of the warehouse's catalogued schemas
    (*allowed*), the database part is dropped, so the statement reads the warehouse's own copy; nothing else changes,
    and every other name is left for :func:`check_schemas` to judge. A statement that does not parse is returned as
    written (the checks refuse it).
    """
    allowed_lc = {a.lower() for a in allowed}
    try:
        statements = [s for s in sqlglot.parse(sql or "", read=dialect or None) if s is not None]
    except sqlglot.errors.ParseError:
        return sql
    changed = False
    for root in statements:
        for t in root.find_all(exp.Table):
            if t.catalog and (t.db or "").lower() in allowed_lc:
                t.set("catalog", None)
                changed = True
    return "; ".join(s.sql(dialect=dialect or None) for s in statements) if changed else sql


def check_schemas(
    sql: str,
    *,
    database: str,
    allowed: frozenset[str] | set[str],
    dialect: str = "postgres",
    default_schema: str = "public",
) -> None:
    """S-4: *sql* may read only tables in the warehouse's catalogued schemas (*allowed*); else :class:`UnsafeSql`.

    An unqualified table is read from *default_schema* (the search path the pool resets to). A table in another
    database (``db.schema.table``) is refused. System schemas are left to the rules above (refused for PostgreSQL by
    :func:`check_read_only`; metadata reads stay possible on other engines).
    """
    allowed_lc = {a.lower() for a in allowed}
    if not allowed_lc:
        raise UnsafeSql(f"no catalogued schemas for {database}: build the semantic layer first")
    for catalog, schema, name in referenced_tables(sql, dialect):
        if catalog and catalog != database.lower():
            raise UnsafeSql(f"{catalog}.{schema}.{name} is in another database")
        target = schema or default_schema.lower()
        if target in _SYSTEM_SCHEMAS:
            continue
        if target not in allowed_lc:
            raise UnsafeSql(
                f"schema {target} is not one of this organisation's catalogued schemas ({', '.join(sorted(allowed_lc))})"
            )


class ResultTooLarge(Exception):
    """A row or the whole result is over the byte budget."""


class QueryTimeout(Exception):
    """The query used up its total time across fetches."""


def plan_cost(conn: Any, sql: str) -> float:
    """The planner's total cost estimate for *sql* (EXPLAIN without ANALYZE: nothing runs)."""
    row = conn.execute(f"EXPLAIN (FORMAT JSON) {sql}").fetchone()  # noqa: S608 — regenerated from a checked tree
    plan = row[0] if row else None
    if isinstance(plan, str):
        import json  # noqa: PLC0415

        plan = json.loads(plan)
    try:
        return float(plan[0]["Plan"]["Total Cost"])
    except (TypeError, KeyError, IndexError, ValueError):
        return 0.0


def execute_read_only(
    pool: Any,
    sql: str,
    *,
    timeout_s: float,
    max_rows: int,
    snapshot: list[str] | None = None,
    max_bytes: int | None = None,
    max_cost: float | None = None,
) -> tuple[list[str], list[tuple], bool]:
    """Run a query returned by :func:`check_read_only` on a psycopg pool.

    READ ONLY transaction, local statement/lock/idle timeouts, always rolled back (a smuggled session ``SET`` is
    undone). Rows come through a server-side cursor in batches; a row over ``MAX_ROW_BYTES`` raises inside Postgres
    (before it is sent), and the result stops at ``MAX_RESULT_BYTES`` (``truncated``). Returns (columns, rows,
    truncated). The transaction is REPEATABLE READ, so every fetch reads one snapshot; when *snapshot* is a list, that
    snapshot (``pg_current_snapshot()``) is appended to it — two queries with the same snapshot read the same data.
    *max_bytes* replaces ``MAX_RESULT_BYTES`` as the whole-result budget when given.
    """
    budget = MAX_RESULT_BYTES if max_bytes is None else int(max_bytes)
    ms = f"{max(100, int(timeout_s * 1000))}ms"
    wrapped = (
        f"SELECT harness_query.* FROM ({sql}) AS harness_query "  # noqa: S608 — regenerated from a checked tree
        f"WHERE CASE WHEN octet_length(harness_query::text) > {MAX_ROW_BYTES} "
        # the error expression depends on the row, so the planner cannot fold it to a constant and raise early
        f"THEN CAST('harness_row_too_large:' || octet_length(harness_query::text) AS integer) = 0 ELSE true END "
        f"LIMIT {int(max_rows) + 1}"
    )
    rows: list[tuple] = []
    size = 0
    truncated = False
    deadline = time.monotonic() + timeout_s
    with pool.connection() as conn:
        with conn.transaction(force_rollback=True):
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            # no parallel workers and a modest work_mem: one person's query cannot take the cluster's CPU or memory
            snap = conn.execute(
                "SELECT set_config('statement_timeout', %s, true), set_config('lock_timeout', %s, true), "
                "set_config('idle_in_transaction_session_timeout', %s, true), set_config('work_mem', '16MB', true), "
                "set_config('max_parallel_workers_per_gather', '0', true), "
                # no JIT: the planner over-estimates the tiles' CTEs, so every query paid ~250 ms compiling for a
                # few ms of work on tables this small (EXPLAIN ANALYZE, Corvane budget control, 19 Nov 2026)
                "set_config('jit', 'off', true), "
                "set_config('standard_conforming_strings', 'on', true), pg_current_snapshot()::text",
                (ms, ms, ms),
            ).fetchone()
            if snapshot is not None and snap:
                snapshot.append(str(snap[-1]))
            # model-written SQL only (*max_cost*): a dashboard's compiled query is trusted and pays no extra round trip
            cost = plan_cost(conn, wrapped) if max_cost is not None else 0.0
            if max_cost is not None and cost > max_cost:
                raise QueryTooHeavy(
                    f"the query is estimated too heavy to run (planner cost {cost:,.0f}, limit {max_cost:,.0f}): "
                    "filter, aggregate or limit it first"
                )
            try:
                with conn.cursor(name="harness_read") as cur:
                    cur.execute(wrapped)
                    columns: list[str] = []
                    while True:
                        # statement_timeout is per statement and every FETCH is one, so the total is bounded here:
                        # each fetch gets only the time left of the whole call (Loop B second review, P2-N1).
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise QueryTimeout(
                                f"query exceeded {timeout_s:g}s in total"
                            )
                        conn.execute(
                            "SELECT set_config('statement_timeout', %s, true)",
                            (f"{max(1, int(remaining * 1000))}ms",),
                        )
                        batch = cur.fetchmany(50)
                        if not columns and cur.description:
                            columns = [d.name for d in cur.description]
                        if not batch:
                            break
                        for row in batch:
                            size += sum(len(str(v)) for v in row)
                            if size > budget or len(rows) >= max_rows:
                                truncated = True
                                break
                            rows.append(row)
                        if truncated:
                            break
            except Exception as exc:  # noqa: BLE001
                if "harness_row_too_large" in str(exc):
                    raise ResultTooLarge(
                        f"a result row is larger than {MAX_ROW_BYTES // 1024} KB"
                    ) from exc
                raise
    return columns, rows, truncated


def check_read_only_structure(sql: str, dialect: str) -> str:
    """For engines other than PostgreSQL: *sql* if it parses in *dialect* as exactly one query with no write, DDL,
    session or transaction node anywhere in it; else :class:`UnsafeSql`. Weaker than :func:`check_read_only` (no
    function allow-list, which is PostgreSQL-specific), so these engines also need a read-only credential."""
    text = (sql or "").strip()
    if not text or len(text) > 20_000:
        raise UnsafeSql("empty or too long")
    try:
        statements = [s for s in sqlglot.parse(text, read=dialect or None) if s is not None]
    except sqlglot.errors.ParseError as exc:
        raise UnsafeSql(f"could not be parsed as {dialect or 'SQL'}") from exc
    if len(statements) != 1:
        raise UnsafeSql("exactly one statement is allowed")
    if not isinstance(statements[0], exp.Query):
        raise UnsafeSql("only SELECT / WITH queries are allowed")
    for node in statements[0].walk():
        if isinstance(node, _FORBIDDEN_NODES):
            raise UnsafeSql(f"{type(node).__name__} is not allowed")
    return text
