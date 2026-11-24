"""What a registered metric is, and the checks its definition passes before anything compiles it.

A metric is defined over one module's data contract (``modules/<id>/data/contract.yaml``), never over an
organisation's own tables: the organisation's binding maps its tables onto the contract, so every organisation that
binds the module gets the same definition. Either

* a **base** metric: one aggregate ``expression`` over the columns of one contract ``entity`` (optionally with a fixed
  ``where`` condition), dated by its ``time_column``; or
* a **derived** metric: a ``formula`` of other registered metrics (arithmetic, ``nullif`` and numbers only).

The expression grammar is deliberately small: column names of the entity, numbers, string literals in ``where``,
arithmetic, comparisons, ``IN``, ``AND``/``OR``/``NOT``, the aggregates ``sum``, ``count``, ``avg``, ``min``,
``max`` (with ``FILTER (WHERE …)``), ``nullif``, ``coalesce``, ``abs`` and ``round``. No subquery, no other function,
no table outside the entity. So a definition can only say *how* a figure is computed from the entity's rows.
"""

from __future__ import annotations

import re
from typing import Any, Literal

import sqlglot
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlglot import exp

_IDENT = r"^[a-z_][a-z0-9_]*$"
Unit = Literal["currency", "count", "quantity", "percent", "ratio"]
TimeBasis = Literal["flow", "snapshot"]
PeriodDates = Literal["month_start", "month_end", "day"]
Status = Literal["draft", "approved", "retired"]


class DefinitionError(ValueError):
    """A metric definition that does not pass the registry's checks."""


class Via(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    entity: str = Field(pattern=_IDENT)
    key: str = Field(pattern=_IDENT)


class Dimension(BaseModel):
    """A column a figure may be split or filtered by: of the metric's entity, or of the entity it joins on a key."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    column: str | None = Field(default=None, pattern=_IDENT)
    via: Via | None = None


class MetricDef(BaseModel):
    """One version of one metric (the seed's version 1, or a version proposed in Admin → Data → Metrics)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=_IDENT, max_length=80)
    module: str = Field(pattern=_IDENT)
    name: str = Field(min_length=1, max_length=120)
    synonyms: tuple[str, ...] = ()
    description: str = Field(default="", max_length=600)
    entity: str | None = Field(default=None, pattern=_IDENT)
    expression: str | None = Field(default=None, max_length=2000)
    where: str | None = Field(default=None, max_length=2000)
    formula: str | None = Field(default=None, max_length=2000)
    time_column: str | None = Field(default=None, pattern=_IDENT)
    time_basis: TimeBasis = "flow"
    period_dates: PeriodDates | None = None
    per_day: bool = False
    unit: Unit
    unit_label: str | None = Field(default=None, max_length=40)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    currency_column: str | None = Field(default=None, pattern=_IDENT)
    grain: str | None = Field(default=None, max_length=40)
    higher_is_better: bool | None = None
    dimensions: dict[str, Dimension] = Field(default_factory=dict)
    source: str = Field(default="", max_length=1000)
    decided: str | None = Field(default=None, max_length=1000)
    shown_on: tuple[str, ...] = ()
    status: Status = "approved"

    @model_validator(mode="after")
    def _shape(self) -> "MetricDef":
        base = self.expression is not None
        if base == (self.formula is not None):
            raise DefinitionError(
                f"{self.id}: a metric has either an expression (with an entity) or a formula"
            )
        if base and not self.entity:
            raise DefinitionError(f"{self.id}: an expression is read from one entity")
        if not base and (self.entity or self.where or self.time_column):
            raise DefinitionError(
                f"{self.id}: a formula takes its entities and dates from its metrics"
            )
        if self.unit == "currency" and not base and not self.currency:
            raise DefinitionError(f"{self.id}: a currency formula names its currency")
        if (
            self.unit == "currency"
            and base
            and (self.currency is None) == (self.currency_column is None)
        ):
            raise DefinitionError(
                f"{self.id}: a currency metric names exactly one of currency or currency_column"
            )
        if self.unit != "currency" and (self.currency or self.currency_column):
            raise DefinitionError(f"{self.id}: only a currency metric has a currency")
        if self.per_day and not self.time_column:
            raise DefinitionError(f"{self.id}: a daily average needs a date column")
        if self.time_basis == "snapshot" and not self.time_column:
            raise DefinitionError(f"{self.id}: a snapshot is taken on a date column")
        for s in self.shown_on:
            if len(s.split("/")) != 3:
                raise DefinitionError(
                    f"{self.id}: shown_on is <dashboard>/<tile>/<card label>, not {s!r}"
                )
        return self

    @property
    def derived(self) -> bool:
        return self.formula is not None

    def public(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


# --------------------------------------------------------------------------- the expression grammar

_AGGREGATES = {"sum", "count", "avg", "min", "max"}
_SCALARS = {"nullif", "coalesce", "abs", "round"}
_ALLOWED_NODES: tuple[type, ...] = (
    exp.Column, exp.Identifier, exp.Literal, exp.Paren, exp.Neg, exp.Star, exp.Null, exp.Boolean,
    exp.Add, exp.Sub, exp.Mul, exp.Div, exp.Mod,
    exp.EQ, exp.NEQ, exp.GT, exp.GTE, exp.LT, exp.LTE, exp.In, exp.Is, exp.Not, exp.And, exp.Or,
    exp.Between, exp.Filter, exp.Where, exp.Tuple,
    exp.Sum, exp.Count, exp.Avg, exp.Min, exp.Max, exp.Nullif, exp.Coalesce, exp.Abs, exp.Round,
)  # fmt: skip


def parse_expression(
    text: str, *, columns: set[str], aggregate: bool, metrics: set[str] | None = None
) -> exp.Expression:
    """Parse and check one expression. ``columns``: the names it may use (the entity's columns, or for a formula the
    metric ids in ``metrics``). ``aggregate``: whether it must aggregate (an expression) or must not (a where)."""
    try:
        tree = sqlglot.parse_one(text, read="postgres")
    except sqlglot.errors.ParseError as e:
        raise DefinitionError(
            f"not an expression: {str(e).splitlines()[0][:200]}"
        ) from e
    if isinstance(tree, (exp.Select, exp.Union, exp.Subquery)) or tree.find(
        exp.Select, exp.Subquery, exp.Table
    ):
        raise DefinitionError(
            "a definition has no query of its own: name the entity's columns only"
        )
    names = metrics if metrics is not None else columns
    for node in tree.walk():
        if not isinstance(node, _ALLOWED_NODES):
            fn = node.sql_name() if isinstance(node, exp.Func) else type(node).__name__
            raise DefinitionError(f"{fn!r} is not allowed in a metric definition")
        if isinstance(node, exp.Column):
            if node.table:
                raise DefinitionError(
                    f"{node.sql()!r}: name the column alone, not its table"
                )
            if node.name not in names:
                raise DefinitionError(
                    f"{node.name!r} is not {'a registered metric' if metrics is not None else 'a column of the entity'}"
                )
        if isinstance(node, exp.Star) and not isinstance(node.parent, exp.Count):
            raise DefinitionError("'*' only in count(*)")
        if isinstance(node, exp.Literal) and node.is_string and metrics is not None:
            raise DefinitionError("a formula has no text values")
    has_agg = any(
        isinstance(n, (exp.Sum, exp.Count, exp.Avg, exp.Min, exp.Max))
        for n in tree.walk()
    )
    if metrics is None:
        if aggregate and not has_agg:
            raise DefinitionError(
                "the expression aggregates the entity's rows (sum, count, avg, min or max)"
            )
        if not aggregate and has_agg:
            raise DefinitionError("a where condition does not aggregate")
    elif has_agg:
        raise DefinitionError(
            "a formula combines metrics; it does not aggregate rows itself"
        )
    return tree


def entity_columns(contract: dict[str, Any], entity: str) -> set[str]:
    ent = (contract.get("entities") or {}).get(entity)
    if ent is None:
        raise DefinitionError(f"{entity!r} is not an entity of the module's contract")
    return set((ent.get("columns") or {}).keys())


def check(m: MetricDef, contract: dict[str, Any], known_metrics: set[str]) -> None:
    """Every check a definition passes before it is stored or compiled (raises :class:`DefinitionError`)."""
    if m.derived:
        parse_expression(
            m.formula or "",
            columns=set(),
            aggregate=False,
            metrics=known_metrics - {m.id},
        )
        for name, d in m.dimensions.items():
            if d.column or d.via:
                raise DefinitionError(
                    f"{m.id}: a formula's dimension {name!r} comes from its metrics"
                )
        return
    cols = entity_columns(contract, m.entity or "")
    parse_expression(m.expression or "", columns=cols, aggregate=True)
    if m.where:
        parse_expression(m.where, columns=cols, aggregate=False)
    for c in (m.time_column, m.currency_column):
        if c and c not in cols:
            raise DefinitionError(f"{m.id}: {c!r} is not a column of {m.entity}")
    for name, d in m.dimensions.items():
        if not re.match(_IDENT, name) or not d.column:
            raise DefinitionError(f"{m.id}: dimension {name!r} names a column")
        if d.via:
            if d.via.key not in cols:
                raise DefinitionError(
                    f"{m.id}: dimension {name!r} joins on {d.via.key!r}, not a column of {m.entity}"
                )
            other = entity_columns(contract, d.via.entity)
            if d.column not in other or d.via.key not in other:
                raise DefinitionError(
                    f"{m.id}: dimension {name!r}: {d.via.entity} has no {d.column} or {d.via.key}"
                )
        elif d.column not in cols:
            raise DefinitionError(
                f"{m.id}: dimension {name!r}: {d.column!r} is not a column of {m.entity}"
            )


def formula_metrics(m: MetricDef) -> list[str]:
    """The metric ids a formula uses, in order of first use."""
    if not m.derived:
        return []
    tree = sqlglot.parse_one(m.formula or "", read="postgres")
    return list(dict.fromkeys(c.name for c in tree.find_all(exp.Column)))
