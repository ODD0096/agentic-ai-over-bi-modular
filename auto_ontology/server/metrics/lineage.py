"""Which warehouse table and column a contract column is read from, from the organisation's binding.

A binding maps the organisation's tables onto a module's contract as CTEs (``entity AS (SELECT … FROM schema.table
…)``). For a projection that is a plain column (``s.ecl_amount`` or ``amount_usd``) the source is that column of the
table its alias names; anything computed has no single source (``None``), and is never presented as one.
"""

from __future__ import annotations

from functools import lru_cache

import sqlglot
from sqlglot import exp


@lru_cache(maxsize=256)
def _ctes(with_sql: str) -> dict[str, exp.Select]:
    if not (with_sql or "").strip():
        return {}
    try:
        tree = sqlglot.parse_one(
            f"WITH {with_sql.strip().rstrip(',')} SELECT 1", read="postgres"
        )
    except sqlglot.errors.ParseError:
        return {}
    out: dict[str, exp.Select] = {}
    for cte in tree.find_all(exp.CTE):
        if isinstance(cte.this, exp.Select):
            out[cte.alias_or_name] = cte.this
    return out


def _tables(select: exp.Select) -> tuple[dict[str, str], str | None]:
    """alias -> schema.table of the select's own FROM and JOINs, and the FROM table."""
    aliases: dict[str, str] = {}
    first = None
    sources = []
    frm = select.args.get("from_") or select.args.get(
        "from"
    )  # the key's name differs between sqlglot versions
    if frm is not None:
        sources.append(frm.this)
    sources += [j.this for j in select.args.get("joins") or []]
    for t in sources:
        if not isinstance(t, exp.Table) or not t.args.get("db"):
            continue
        name = f"{t.args['db'].name}.{t.name}".lower()
        aliases[(t.alias_or_name or t.name).lower()] = name
        aliases.setdefault(t.name.lower(), name)
        first = first or name
    return aliases, first


def source_table(with_sql: str, entity: str) -> str | None:
    """The warehouse table an entity's rows come from (its FROM table), or None."""
    sel = _ctes(with_sql).get(entity)
    return _tables(sel)[1] if sel is not None else None


def single_table(with_sql: str, entity: str) -> bool:
    """True when the entity is a plain projection of one table (no join, filter, grouping or computed column): a
    figure of the entity is then a figure of that table."""
    sel = _ctes(with_sql).get(entity)
    if (
        sel is None
        or sel.args.get("joins")
        or sel.args.get("where")
        or sel.args.get("group")
    ):
        return False
    return all(isinstance(e.unalias(), exp.Column) for e in sel.expressions)


def source_column(with_sql: str, entity: str, column: str) -> tuple[str, str] | None:
    """(schema.table, column) a contract column of the entity is read from, or None when it is computed."""
    sel = _ctes(with_sql).get(entity)
    if sel is None:
        return None
    aliases, first = _tables(sel)
    for e in sel.expressions:
        if e.alias_or_name.lower() != column.lower():
            continue
        col = e.unalias()
        if not isinstance(col, exp.Column):
            return None
        table = (
            aliases.get(col.table.lower())
            if col.table
            else (first if len(set(aliases.values())) == 1 else None)
        )
        return (table, col.name.lower()) if table else None
    return None


def warehouse_sql(with_sql: str, entity: str, expression: str, where: str | None = None) -> str | None:
    """A metric's definition in the warehouse's own terms: its expression and condition with every contract column
    replaced by the binding's projection (``amount`` → ``-j.amount_dc``), over the binding's FROM, JOINs and WHERE.

    For the chat, which writes SQL on the warehouse tables and never sees the binding: it must compute a registered
    figure exactly as the registry does, signs and filters included. None when the entity's CTE cannot be read or
    uses what a one-line statement cannot carry (GROUP BY, DISTINCT, UNION, a CTE of another entity)."""
    sel = _ctes(with_sql).get(entity)
    if sel is None or sel.args.get("group") or sel.args.get("distinct"):
        return None
    if _tables(sel)[1] is None:  # reads another CTE, not a warehouse table
        return None
    projections = {(p.alias_or_name or "").lower(): (p.this if isinstance(p, exp.Alias) else p) for p in sel.expressions}

    def resolve(text: str) -> exp.Expression:
        tree = sqlglot.parse_one(text, read="postgres")

        def swap(node: exp.Expression) -> exp.Expression:
            if isinstance(node, exp.Column) and not node.table and node.name.lower() in projections:
                return exp.Paren(this=projections[node.name.lower()].copy())
            return node

        return tree.transform(swap)

    try:
        out = sel.copy()
        out.set("expressions", [resolve(expression)])
        if where:
            out = out.where(resolve(where), copy=False)
        return out.sql(dialect="postgres")
    except sqlglot.errors.ParseError:
        return None
