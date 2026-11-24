"""Metric + dimensions + period + filters → one read-only SQL statement through the organisation's binding.

Two forms:

* **standalone** (:func:`compile_sql`): a whole statement, ``WITH <the binding's CTEs> SELECT [dimensions,] value``,
  for a period given as dates; filters are values (quoted here, never spliced raw).
* **fragment** (:func:`fragment`): a scalar subquery for a dashboard card, ``{{metric:<id>}}`` (this period) or
  ``{{metric_prev:<id>}}`` (the previous period) in a tile's SQL. It reads the module's CTEs the tile already has
  and uses the tile's own tokens (``:cur_start`` … ``:division``), which the dashboard engine fills with validated
  values. A filter of the dashboard is applied when the metric has that dimension; a metric without it is
  organisation-wide on every filter (as the card that shows it says).

Periods: a *flow* metric reads the rows dated in the period; a *snapshot* metric reads the rows of the last date on or
before the period's end (a balance is never added up over dates). A daily average divides by the period's days.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Mapping

import sqlglot
from sqlglot import exp

from auto_ontology.server.metrics.definition import (
    DefinitionError,
    MetricDef,
    formula_metrics,
)
from auto_ontology.server.metrics.registry import OrgMetrics

_TOKEN = re.compile(r"\{\{\s*(metric|metric_prev)\s*:\s*([a-z_][a-z0-9_]*)\s*\}\}")
_MAX_DEPTH = 4


class CompileError(ValueError):
    """The metric cannot be compiled as asked (unknown metric or dimension, a draft, a split a formula cannot do)."""


@dataclass(frozen=True)
class Compiled:
    metric: str
    version: int
    sql: str
    dimensions: tuple[str, ...]
    start: date | None
    end: date | None


# --------------------------------------------------------------------------- periods


def period_bounds(period: str) -> tuple[date, date]:
    """'2026-10', '2026-Q3', '2026' or '2026-01-01..2026-03-31' → (first day, last day)."""
    p = (period or "").strip()
    if m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})\.\.(\d{4})-(\d{2})-(\d{2})", p):
        a, b = date(*map(int, m.group(1, 2, 3))), date(*map(int, m.group(4, 5, 6)))
        if b < a:
            raise CompileError("the period ends before it starts")
        return a, b
    if m := re.fullmatch(r"(\d{4})-(\d{2})", p):
        y, mo = int(m[1]), int(m[2])
        if not 1 <= mo <= 12:
            raise CompileError(f"not a month: {p!r}")
        return date(y, mo, 1), date(y, mo, calendar.monthrange(y, mo)[1])
    if m := re.fullmatch(r"(\d{4})-?[Qq]([1-4])", p):
        y, q = int(m[1]), int(m[2])
        end_m = q * 3
        return date(y, end_m - 2, 1), date(y, end_m, calendar.monthrange(y, end_m)[1])
    if m := re.fullmatch(r"(\d{4})", p):
        return date(int(m[1]), 1, 1), date(int(m[1]), 12, 31)
    raise CompileError(
        f"not a period: {p!r} (a month 2026-10, a quarter 2026-Q3, a year 2026 or a..b dates)"
    )


def _lit(v: Any) -> str:
    if isinstance(v, bool) or v is None:
        raise CompileError("a filter value is text or a number")
    if isinstance(v, (int, float)):
        return repr(v)
    s = str(v)
    if "\x00" in s or len(s) > 200:
        raise CompileError("a filter value is short text")
    return "'" + s.replace("'", "''") + "'"


def _date(d: date | str) -> str:
    return f"DATE '{d.isoformat()}'" if isinstance(d, date) else str(d)


# --------------------------------------------------------------------------- base metrics


def _qualify(text: str, alias: str) -> str:
    """The expression with every column qualified by the entity's alias (the joined entities share column names)."""
    tree = sqlglot.parse_one(text, read="postgres")
    for c in list(tree.find_all(exp.Column)):
        c.set("table", exp.to_identifier(alias))
    return tree.sql("postgres")


def _joins(m: MetricDef, used: list[str]) -> tuple[str, dict[str, str]]:
    """LEFT JOINs for the dimensions used, one per joined entity and key; dimension -> qualified column."""
    joins, cols, seen = [], {}, {}
    for name in used:
        d = m.dimensions[name]
        if d.via is None:
            cols[name] = f"m.{d.column}"
            continue
        key = (d.via.entity, d.via.key)
        if key not in seen:
            seen[key] = f"j{len(seen) + 1}"
            joins.append(
                f"LEFT JOIN {d.via.entity} {seen[key]} ON {seen[key]}.{d.via.key} = m.{d.via.key}"
            )
        cols[name] = f"{seen[key]}.{d.column}"
    return " ".join(joins), cols


def _base_select(
    m: MetricDef,
    *,
    start: str,
    end: str,
    group: list[str],
    filters: Mapping[str, str],
    tile: bool = False,
) -> str:
    """The SELECT of a base metric. ``filters``: dimension -> an SQL value (a quoted literal, or a tile's token; with
    ``tile`` the token's value 'all' means no filter)."""
    joins, cols = _joins(m, list(dict.fromkeys([*group, *filters])))
    value = _qualify(m.expression or "", "m")
    if m.per_day:
        value = f"({value}) / (({end}) - ({start}) + 1)"
    where = []
    if m.time_column:
        tc = f"m.{m.time_column}"
        if m.time_basis == "snapshot":
            where.append(
                f"{tc} = coalesce((SELECT max({m.time_column}) FROM {m.entity} WHERE {m.time_column} <= {end}), "
                f"(SELECT min({m.time_column}) FROM {m.entity}))"
            )
        else:
            where.append(f"{tc} BETWEEN {start} AND {end}")
    if m.where:
        where.append(f"({_qualify(m.where, 'm')})")
    for k, v in filters.items():
        where.append(
            f"({v} = 'all' OR {cols[k]} = {v})" if tile else f"{cols[k]} = {v}"
        )
    sel = ", ".join([f"{cols[g]} AS {g}" for g in group] + [f"{value} AS value"])
    sql = f"SELECT {sel} FROM {m.entity} m {joins}".rstrip()
    if where:
        sql += " WHERE " + " AND ".join(where)
    if group:
        sql += (
            " GROUP BY "
            + ", ".join(cols[g] for g in group)
            + " ORDER BY "
            + ", ".join(cols[g] for g in group)
        )
    return sql


def _require(org: OrgMetrics, metric_id: str) -> tuple[MetricDef, int]:
    v = org.current(metric_id)
    if v is None:
        drafts = [x for x in org.versions.get(metric_id, []) if x.status == "draft"]
        if drafts:
            raise CompileError(
                f"{metric_id} is a draft: it is used once it is approved"
            )
        raise CompileError(
            f"{metric_id} is not a registered metric of this organisation"
        )
    return v.metric, v.version


# --------------------------------------------------------------------------- standalone


def compile_sql(
    org: OrgMetrics,
    metric_id: str,
    *,
    start: date,
    end: date,
    dimensions: tuple[str, ...] | list[str] = (),
    filters: Mapping[str, Any] | None = None,
) -> Compiled:
    """One SELECT returning ``value`` (and one column per dimension) for the period [start, end]."""
    m, version = _require(org, metric_id)
    dims = list(dict.fromkeys(dimensions))
    filters = dict(filters or {})
    for d in [*dims, *filters]:
        if d not in m.dimensions:
            raise CompileError(
                f"{m.name} cannot be split or filtered by {d!r} (it allows: "
                f"{', '.join(m.dimensions) or 'nothing'})"
            )
    if m.derived:
        if dims:
            raise CompileError(
                f"{m.name} is a formula of other metrics: it is not split by a dimension"
            )
        expr = _formula(
            org,
            m,
            start=_date(start),
            end=_date(end),
            filters=filters,
            depth=0,
            standalone=True,
        )
        return Compiled(
            metric_id, version, f"SELECT {expr} AS value", tuple(dims), start, end
        )
    body = _base_select(
        m,
        start=_date(start),
        end=_date(end),
        group=dims,
        filters={k: _lit(v) for k, v in filters.items()},
    )
    with_sql = org.binding_with(m.module)
    sql = f"WITH {with_sql} {body}" if with_sql else body
    return Compiled(metric_id, version, sql, tuple(dims), start, end)


def _formula(
    org: OrgMetrics,
    m: MetricDef,
    *,
    start: str,
    end: str,
    filters: Mapping[str, Any],
    depth: int,
    standalone: bool,
    tile_filters: Mapping[str, str] | None = None,
    module: str | None = None,
) -> str:
    if depth > _MAX_DEPTH:
        raise CompileError(f"{m.name}: formulas nest too deep")
    tree = sqlglot.parse_one(m.formula or "", read="postgres")
    parts: dict[str, str] = {}
    for mid in formula_metrics(m):
        part, _ = _require(org, mid)
        f = {k: v for k, v in filters.items() if k in part.dimensions}
        if part.derived:
            parts[mid] = (
                "("
                + _formula(
                    org,
                    part,
                    start=start,
                    end=end,
                    filters=f,
                    depth=depth + 1,
                    standalone=standalone,
                    tile_filters=tile_filters,
                    module=module,
                )
                + ")"
            )
        elif standalone:
            body = _base_select(
                part,
                start=start,
                end=end,
                group=[],
                filters={k: _lit(v) for k, v in f.items()},
            )
            w = org.binding_with(part.module)
            parts[mid] = f"(WITH {w} {body})" if w else f"({body})"
        else:
            parts[mid] = _fragment_body(
                org,
                part,
                start=start,
                end=end,
                tile_filters=tile_filters or {},
                module=module,
            )
    for c in list(tree.find_all(exp.Column)):
        c.replace(exp.Var(this=f"__metric_{c.name}__"))
    sql = tree.sql("postgres")
    for mid, sub in parts.items():
        sql = sql.replace(f"__metric_{mid}__", sub)
    return sql


# --------------------------------------------------------------------------- dashboard cards


def _fragment_body(
    org: OrgMetrics,
    m: MetricDef,
    *,
    start: str,
    end: str,
    tile_filters: Mapping[str, str],
    module: str | None,
) -> str:
    dims = {k: v for k, v in tile_filters.items() if k in m.dimensions}
    if module and module != m.module:
        # a card of another module: that module must provide every entity and column the metric reads, by the same names
        mine = org.contract(module).get("entities") or {}
        vias = [m.dimensions[k].via for k in dims if m.dimensions[k].via]
        for e in dict.fromkeys([m.entity or "", *(v.entity for v in vias if v)]):
            have = set(((mine.get(e) or {}).get("columns") or {}))
            missing = _used(m, e, list(dims)) - have
            if e not in mine or missing:
                raise CompileError(
                    f"{m.name} reads {e} ({', '.join(sorted(missing)) or 'the entity'}), which the "
                    f"{module} module does not provide"
                )
    return (
        "("
        + _base_select(m, start=start, end=end, group=[], filters=dims, tile=True)
        + ")"
    )


def _used(m: MetricDef, entity: str, dims: list[str]) -> set[str]:
    """The columns of ``entity`` the metric reads, with the dimensions ``dims``."""
    out: set[str] = set()
    if entity == m.entity:
        for text in (m.expression, m.where):
            if text:
                out |= {
                    c.name
                    for c in sqlglot.parse_one(text, read="postgres").find_all(
                        exp.Column
                    )
                }
        out |= {c for c in (m.time_column, m.currency_column) if c}
    for name in dims:
        d = m.dimensions[name]
        if d.via is None:
            if entity == m.entity and d.column:
                out.add(d.column)
        elif entity == d.via.entity:
            out |= {d.column or "", d.via.key}
        elif entity == m.entity:
            out.add(d.via.key)
    return out - {""}


def fragment(
    org: OrgMetrics,
    metric_id: str,
    *,
    prev: bool,
    tile_filters: Mapping[str, str],
    module: str | None = None,
) -> str:
    """The scalar subquery a dashboard card reads: this period (or the previous one) with the tile's filter tokens."""
    m, _ = _require(org, metric_id)
    start, end = (":prev_start", ":prev_end") if prev else (":cur_start", ":cur_end")
    if m.derived:
        return (
            "("
            + _formula(
                org,
                m,
                start=start,
                end=end,
                filters={},
                depth=0,
                standalone=False,
                tile_filters=tile_filters,
                module=module,
            )
            + ")"
        )
    return _fragment_body(
        org, m, start=start, end=end, tile_filters=tile_filters, module=module
    )


def expand_tile_sql(
    org: OrgMetrics, sql: str, *, filters: list[str], module: str | None
) -> tuple[str, list[str]]:
    """A tile's SQL with every ``{{metric:<id>}}`` / ``{{metric_prev:<id>}}`` replaced by the registered metric's
    fragment; returns the SQL and the metric ids it now reads."""
    used: list[str] = []
    tile_filters = {f: f":{f}" for f in filters}

    def sub(mt: re.Match[str]) -> str:
        used.append(mt.group(2))
        return fragment(
            org,
            mt.group(2),
            prev=mt.group(1) == "metric_prev",
            tile_filters=tile_filters,
            module=module,
        )

    return _TOKEN.sub(sub, sql), list(dict.fromkeys(used))


def has_tokens(sql: str) -> bool:
    return bool(_TOKEN.search(sql or ""))


def check_formula_dimensions(org: OrgMetrics, m: MetricDef) -> None:
    """A formula's declared dimensions are dimensions of every metric it uses."""
    for name in m.dimensions:
        for mid in formula_metrics(m):
            part = org.metric(mid)
            if part is not None and name not in part.dimensions:
                raise DefinitionError(
                    f"{m.id}: dimension {name!r} is not a dimension of {mid}"
                )
