"""Finance Verification Gate (spec P3, ADR-15): deterministic checks of figure claims against the run's own evidence.

No language model takes part. A claim names a figure and *how* it follows from query results the server itself
produced in this run (an execution id, a row, a column, and one arithmetic operation). The gate recomputes the figure
in ``Decimal`` from those cells and checks, per claim:

``evidence``    every operand is a cell of a ``data.sql_read`` result of this run (user, tenant, trace); a document
                never verifies a number;
``provenance``  the executed SQL traces every used column to the warehouse: one plain table (not a view), no join,
                subquery, CTE, union, window, DISTINCT, LIMIT, HAVING, TABLESAMPLE, FROM ONLY, ROLLUP/CUBE or
                aggregate FILTER; the value column is a base column or SUM of one (COUNT for counts); scope columns are bare base columns; WHERE and GROUP BY use scope columns only; the result is
                complete and the operand row is the only row for its scope. A literal, CASE or computed column cannot
                be verified (``unknown``), so a query cannot "say" the figure it is checked against;
``grounding``   the figure, recomputed, equals the stated one exactly at the stated precision (no hidden digits, and the
                precision keeps at least two significant digits);
``entity``      every operand row belongs to the claimed entity (consolidated group figures: not verified here);
``period``      operand periods match the claim; a sum covers exactly the claimed period with no overlap; a change
                compares the claimed period with the comparison period;
``currency``    whenever a currency column is named: one currency across operands, equal to a currency claim; no FX;
                without one, the currency the definitions declare for the value columns;
``authority``   every operand comes from where its measure is authoritative (:mod:`auto_ontology.harness.measures`):
                the defined database, schema-qualified table, value column and aggregation (SUM or COUNT), scope
                columns and currency; anything else fails (a budget table shaped like actuals, a partition, a
                neighbouring column). A measure with no definition is ``unknown``: it can never be ``verified``;
``semantics``   the operands' measures fit the claimed KPI (``KPI_FORMULAS``, ``<m>_change[_pct]``, else the same
                measure; without a measure column, the authoritative column names the measure); no cell counted
                twice; % change on a non-positive base is not meaningful;
``version``     the operands were read from one database snapshot (``pg_current_snapshot``); otherwise a load in
                between cannot be ruled out (``unknown``);
``document``    a cited passage is still readable now, contains the quoted words, is in effect for the period, and —
                when the claim says it states the figure — states the same figure (else ``conflict``);
``consistency`` claims on the same scope in this run (this call or an earlier one) rest on the same figure.

Claim status: ``verified`` (all pass), ``failed`` (a check fails), ``conflict`` (sources disagree), ``unverified``
(something could not be checked). Overall: ``rejected`` if any claim failed; ``needs_review`` on any conflict;
``unverified`` if nothing was verified; ``verified`` only if every claim was verified; otherwise
``partially_verified``. Only ``verified`` may be shown as verified (:func:`assert_label`). Materiality is not chosen by
the caller: every claim counts.
"""

from __future__ import annotations

import hashlib
import re
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field, model_validator

from auto_ontology.harness import measures as measures_mod
from auto_ontology.harness.contracts import (
    CapabilityResult,
    EvidenceRef,
    ServerContext,
    StrictInput,
    new_id,
)

VerificationState = Literal[
    "unverified", "partially_verified", "verified", "needs_review", "rejected"
]
ClaimStatus = Literal["verified", "failed", "conflict", "unverified"]
CheckStatus = Literal["pass", "fail", "conflict", "unknown"]
Op = Literal["value", "sum", "difference", "ratio", "change", "change_pct"]

# Derived KPIs the gate knows: measure -> (operation, operand measures in order). Anything else is "unknown".
KPI_FORMULAS: dict[str, tuple[Op, tuple[str, ...]]] = {
    "gross_profit": ("difference", ("revenue", "cogs")),
    "ebitda_margin": ("ratio", ("ebitda", "revenue")),
    "gross_margin": ("ratio", ("gross_profit", "revenue")),
    "opex_ratio": ("ratio", ("opex", "revenue")),
}

_MAX_CLAIMS = 200
_ID = r"^[A-Za-z0-9_.:-]+$"


# --------------------------------------------------------------------------- contracts


class CellRef(StrictInput):
    execution_id: str = Field(min_length=8, max_length=64, pattern=_ID)
    row: int = Field(ge=0, le=100_000)
    column: str = Field(min_length=1, max_length=120)


class ScopeColumns(StrictInput):
    """Which columns of the evidence rows hold the scope. Unnamed ⇒ that check is ``unknown``, never assumed."""

    entity: str | None = None
    period: str | None = None
    currency: str | None = None
    measure: str | None = None

    def named(self) -> list[str]:
        return [c for c in (self.entity, self.period, self.currency, self.measure) if c]


class DocumentSupport(StrictInput):
    chunk_id: str = Field(min_length=8, max_length=64, pattern=_ID)
    quote: str = Field(min_length=3, max_length=500)
    states_value: bool = False  # the quote is asserted to state this same figure


class FigureClaim(StrictInput):
    claim_id: str = Field(min_length=1, max_length=64, pattern=_ID)
    measure: str = Field(min_length=1, max_length=80)
    value: Decimal
    unit: Literal["currency", "percent", "ratio", "count"]
    scale: Literal[1, 1000, 1_000_000, 1_000_000_000] = 1
    decimals: int = Field(default=0, ge=0, le=6)
    entity: str | None = Field(default=None, max_length=120)
    period: str | None = Field(default=None, max_length=20)
    compare_period: str | None = Field(default=None, max_length=20)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    op: Op = "value"
    operands: list[CellRef] = Field(min_length=1, max_length=400)
    scope_columns: ScopeColumns = Field(default_factory=ScopeColumns)
    documents: list[DocumentSupport] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def _shape(self) -> "FigureClaim":
        n = len(self.operands)
        if self.op == "value" and n != 1:
            raise ValueError("value takes one operand")
        if self.op in ("difference", "ratio", "change", "change_pct") and n != 2:
            raise ValueError(f"{self.op} takes two operands")
        if self.op in ("change", "change_pct") and not self.compare_period:
            raise ValueError(f"{self.op} needs compare_period")
        if self.unit == "currency" and not self.currency:
            raise ValueError("a currency figure names its currency")
        if not self.value.is_finite():
            raise ValueError("the figure is not a number")
        if self.value != self.value.quantize(Decimal(1).scaleb(-self.decimals)):
            # the figure shown must be the figure checked: no hidden digits beyond the stated precision
            raise ValueError("the figure has more decimals than it states")
        return self


class VerifyIn(StrictInput):
    claims: list[FigureClaim] = Field(min_length=1, max_length=_MAX_CLAIMS)


class Check(BaseModel):
    name: str
    status: CheckStatus
    reason: str


class ClaimResult(BaseModel):
    claim_id: str
    status: ClaimStatus
    # the figure as the gate recomputed it, in the claim's unit, scale and precision
    recomputed: str | None = None
    checks: list[Check]


class VerificationResult(BaseModel):
    verification_id: str
    trace_id: str
    state: VerificationState
    publishable_as_verified: bool
    claims: list[ClaimResult]
    summary: dict[str, int]


# --------------------------------------------------------------------------- SQL provenance


@dataclass(frozen=True)
class Provenance:
    """What the executed SQL says about each output column (None = not traceable to one base column)."""

    ok: bool
    why: str = ""
    # output column -> ("column", source) | ("agg", FUNC, source) | ("count", source-or-*)
    outputs: dict[str, tuple[str, ...]] = field(default_factory=dict)
    filter_columns: frozenset[str] = frozenset()
    group_columns: frozenset[str] = frozenset()
    aggregated: bool = False
    table: str = ""
    names: tuple[
        str, ...
    ] = ()  # every output column name, in order, as Postgres names them
    referenced: frozenset[str] = frozenset()  # every column the query mentions


def sql_provenance(sql: str) -> Provenance:
    """Trace the output columns of one executed query to base-table columns (sqlglot, postgres dialect)."""
    import sqlglot  # noqa: PLC0415
    from sqlglot import exp  # noqa: PLC0415

    try:
        tree = sqlglot.parse_one(sql, read="postgres")
    except Exception:  # noqa: BLE001
        return Provenance(False, "the query could not be parsed")
    if not isinstance(tree, exp.Select):
        return Provenance(False, "not a single SELECT")
    blockers = (
        (exp.With, "a CTE"),
        (exp.Subquery, "a subquery"),
        (exp.Union, "a UNION"),
        (exp.Intersect, "an INTERSECT"),
        (exp.Except, "an EXCEPT"),
        (exp.Join, "a join"),
        (exp.Window, "a window function"),
        (exp.Distinct, "DISTINCT"),
        (exp.Limit, "LIMIT"),
        (exp.Offset, "OFFSET"),
        (exp.Having, "HAVING"),
        (exp.Lateral, "LATERAL"),
        (exp.TableSample, "TABLESAMPLE"),
        (exp.Cube, "CUBE"),
        (exp.Rollup, "ROLLUP"),
        (exp.GroupingSets, "GROUPING SETS"),
        (exp.Filter, "an aggregate FILTER"),
    )
    for kind, label in blockers:
        if tree.find(kind) is not None:
            return Provenance(False, f"the query uses {label}")
    if len(list(tree.find_all(exp.Select))) != 1:
        return Provenance(False, "a nested SELECT")
    from_ = tree.args.get("from") or tree.args.get("from_")
    tables = list(from_.find_all(exp.Table)) if from_ else []
    if len(tables) != 1 or not isinstance(tables[0].this, exp.Identifier):
        return Provenance(False, "not exactly one base table")
    if tables[0].args.get("only"):
        return Provenance(False, "FROM ONLY reads part of a table")
    table = tables[0]
    table_name = (
        exp.table_(
            table.this, db=table.args.get("db"), catalog=table.args.get("catalog")
        )
        .sql("postgres")
        .casefold()
    )

    def pg(ident: Any) -> str:
        """A name as Postgres sees it: unquoted identifiers fold to lower case, quoted ones keep their case."""
        if isinstance(ident, exp.Identifier):
            return ident.name if ident.quoted else ident.name.lower()
        return str(ident)

    def src(col: exp.Column) -> str:
        return pg(col.this)

    outputs: dict[str, tuple[str, ...]] = {}
    names: list[str] = []
    for proj in tree.expressions:
        if isinstance(proj, exp.Star) or (
            isinstance(proj, exp.Column) and isinstance(proj.this, exp.Star)
        ):
            return Provenance(False, "SELECT *")
        inner = proj.this if isinstance(proj, exp.Alias) else proj
        if isinstance(proj, exp.Alias):
            name = pg(proj.args.get("alias"))
        elif isinstance(inner, exp.Column):
            name = src(inner)
        else:
            name = proj.alias_or_name
        if name in names:
            return Provenance(False, f"the output name {name} appears twice")
        names.append(name)
        if isinstance(inner, exp.Column):
            # a scope or value column keeps its own name: an alias could pass one column off as another
            if name == src(inner):
                outputs[name] = ("column", src(inner))
        elif isinstance(inner, exp.Sum) and isinstance(inner.this, exp.Column):
            # SUM only (MIN/MAX would present one line as the group's figure), named after its column
            if name == src(inner.this):
                outputs[name] = ("agg", "SUM", src(inner.this))
        elif isinstance(inner, exp.Count):
            arg = inner.this
            if isinstance(arg, exp.Star):
                outputs[name] = ("count", "*")
            elif isinstance(arg, exp.Column):
                outputs[name] = ("count", src(arg))
        # anything else (literal, CASE, arithmetic, cast, function, alias) is simply not traceable

    where = tree.args.get("where")
    filt: set[str] = set()
    if where is not None:
        leaves = (
            exp.EQ,
            exp.NEQ,
            exp.GT,
            exp.GTE,
            exp.LT,
            exp.LTE,
            exp.In,
            exp.Between,
            exp.Is,
        )
        literal = (exp.Literal, exp.Null, exp.Boolean)

        def ok(node: Any) -> bool:
            if isinstance(node, exp.Paren):
                return ok(node.this)
            if isinstance(node, (exp.And, exp.Or)):
                return ok(node.left) and ok(node.right)
            if isinstance(node, exp.Not):
                return ok(node.this)
            if isinstance(node, leaves):
                col = node.this
                if not isinstance(col, exp.Column):
                    return False
                others = [
                    v for k, v in node.args.items() if k != "this" and v is not None
                ]
                flat: list[Any] = []
                for v in others:
                    flat.extend(v if isinstance(v, list) else [v])
                if not all(isinstance(v, literal) for v in flat):
                    return False
                filt.add(src(col))
                return True
            return False

        # only "scope column <op> literal" predicates: a filter without a column (random(), now()) or on the value
        # could drop rows silently
        if not ok(where.this):
            return Provenance(
                False, "the filter is not a plain comparison of columns with literals"
            )
    group = tree.args.get("group")
    grouped = (
        frozenset(src(c) for c in group.find_all(exp.Column)) if group else frozenset()
    )
    if group and any(not isinstance(g, exp.Column) for g in group.expressions):
        return Provenance(False, "GROUP BY on an expression")
    aggregated = any(v[0] in ("agg", "count") for v in outputs.values()) or bool(group)
    referenced = frozenset(
        src(c) for c in tree.find_all(exp.Column) if not isinstance(c.this, exp.Star)
    )
    return Provenance(
        True,
        "",
        outputs,
        frozenset(filt),
        grouped,
        aggregated,
        table_name,
        tuple(names),
        referenced,
    )


# --------------------------------------------------------------------------- the run's own evidence


@dataclass
class _Entry:
    capability_id: str
    output: dict[str, Any]
    refs: list[EvidenceRef]
    sql: str | None = None
    snapshot: str | None = None
    relations: dict[str, Any] | None = None
    database: str | None = (
        None  # the database the query ran on (its evidence ref's source)
    )


class RunEvidence:
    """Results the gateway produced in one run (tenant + user + trace). Filled by the gateway, never by a caller."""

    max_entries = 64

    def __init__(self, tenant_id: str, user_id: str, trace_id: str) -> None:
        self.key = (tenant_id, user_id, trace_id)
        self._by_exec: OrderedDict[str, _Entry] = OrderedDict()
        # figures already recomputed in this run, per scope (consistency across calls)
        self.figures: dict[tuple, Decimal] = {}
        self.lock = threading.Lock()

    def add(self, result: CapabilityResult, *, sql: str | None = None) -> None:
        if result.status != "completed" or result.output is None:
            return
        if result.trace_id != self.key[2]:
            raise ValueError("result belongs to another run")
        is_query = result.capability_id == "data.sql_read"
        snapshot, relations, database = None, None, None
        for r in result.evidence_refs:
            if r.kind == "query_result":
                snapshot = (r.detail or {}).get("snapshot")
                relations = (r.detail or {}).get("relations")
                database = r.source
        # only query results can ground a figure, so only their rows are kept; other results are remembered by id
        self._by_exec[result.execution_id] = _Entry(
            result.capability_id,
            result.output if is_query else {},
            list(result.evidence_refs),
            sql if is_query else None,
            snapshot,
            relations,
            database if is_query else None,
        )
        while len(self._by_exec) > self.max_entries:
            self._by_exec.popitem(last=False)

    def get(self, execution_id: str) -> _Entry | None:
        return self._by_exec.get(execution_id)


class EvidenceRegistry:
    """Bounded in-process map of runs to their evidence (per process; durable run state comes with P2)."""

    def __init__(self, max_runs: int = 256) -> None:
        self._runs: OrderedDict[tuple[str, str, str], RunEvidence] = OrderedDict()
        self._lock = threading.Lock()
        self._max = max_runs

    def for_ctx(self, ctx: ServerContext) -> RunEvidence:
        key = (ctx.tenant_id, ctx.user_id, ctx.trace_id)
        with self._lock:
            run = self._runs.get(key)
            if run is None:
                run = RunEvidence(*key)
                self._runs[key] = run
            self._runs.move_to_end(key)
            while len(self._runs) > self._max:
                self._runs.popitem(last=False)
            return run

    def sink(self, ctx: ServerContext, result: CapabilityResult, parsed: Any) -> None:
        """Gateway hook: keep each completed result (and the SQL it ran) for verification within the same run."""
        if result.capability_id == "finance.verify":
            return
        sql = None
        if result.capability_id == "data.sql_read":
            from auto_ontology.harness.sql_guard import check_read_only  # noqa: PLC0415

            sql = check_read_only(
                parsed.sql
            )  # the exact text that was executed (deterministic regeneration)
        self.for_ctx(ctx).add(result, sql=sql)


# --------------------------------------------------------------------------- periods and numbers

_P_MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
_P_QUARTER = re.compile(r"^(\d{4})-?q([1-4])$", re.I)
_P_YEAR = re.compile(r"^(?:fy)?(\d{4})$", re.I)


def period_months(value: Any) -> frozenset[tuple[int, int]] | None:
    """The calendar months a period covers ('2026-03', '2026-Q1', '2026', 'FY2026' = calendar year); None = unknown.

    A day ('2026-03-31', a date) is not a month: it returns None, so daily rows never "cover" a month.
    """
    if isinstance(value, date):
        return None
    s = str(value or "").strip()
    if m := _P_MONTH.match(s):
        return frozenset({(int(m.group(1)), int(m.group(2)))})
    if m := _P_QUARTER.match(s):
        y, q = int(m.group(1)), int(m.group(2))
        return frozenset({(y, 3 * (q - 1) + i) for i in (1, 2, 3)})
    if m := _P_YEAR.match(s):
        y = int(m.group(1))
        return frozenset({(y, i) for i in range(1, 13)})
    return None


def month_of_date(value: Any, grain: str) -> frozenset[tuple[int, int]] | None:
    """The month a date stands for in a column declared ``month_start`` or ``month_end`` (else None = unknown)."""
    import calendar  # noqa: PLC0415

    if isinstance(value, date):
        d = value
    else:
        try:
            d = date.fromisoformat(str(value or "").strip()[:10])
        except ValueError:
            return None
        if len(str(value).strip()) != 10:
            return None  # a timestamp is not a month
    last = calendar.monthrange(d.year, d.month)[1]
    if (grain == "month_start" and d.day == 1) or (
        grain == "month_end" and d.day == last
    ):
        return frozenset({(d.year, d.month)})
    return None


def _dec(v: Any) -> Decimal | None:
    if isinstance(v, bool) or v is None or isinstance(v, str):
        return (
            None  # a figure is a number in the warehouse, not text that looks like one
        )
    if isinstance(v, float) and abs(v) >= 1e15:
        return (
            None  # rows arrive as JSON floats: exact only up to 15 significant digits
        )
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


_NUM = re.compile(r"-?\d{1,3}(?:[,\s]\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?")


def _numbers(text: str) -> list[Decimal]:
    out = []
    for raw in _NUM.findall(text):
        try:
            out.append(Decimal(re.sub(r"[,\s]", "", raw)))
        except InvalidOperation:
            continue
    return out


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().casefold()


# --------------------------------------------------------------------------- the gate


class DocumentsUnavailable(Exception):
    """Raised by a document fetcher when document knowledge is not configured: the check is unknown, not failed."""


DocFetcher = Callable[
    [ServerContext, str], Any
]  # (ctx, chunk_id) -> object with .text/.effective_date, or None
# (ctx, measure) -> the tenant's authoritative definition, or None. Server configuration only: never caller input.
MeasureLookup = Callable[[ServerContext, str], "measures_mod.MeasureDefinition | None"]


def _default_doc_fetcher(ctx: ServerContext, chunk_id: str) -> Any:
    from auto_ontology.harness.rag.search import fetch_chunk  # noqa: PLC0415

    return fetch_chunk(ctx, chunk_id)


class _Claim:
    def __init__(self, claim: FigureClaim) -> None:
        self.c = claim
        self.checks: list[Check] = []
        self.recomputed: Decimal | None = None
        self.raw: Decimal | None = None

    def add(self, name: str, status: CheckStatus, reason: str) -> None:
        self.checks.append(Check(name=name, status=status, reason=reason[:300]))

    def status(self) -> ClaimStatus:
        s = {c.status for c in self.checks}
        if "fail" in s:
            return "failed"
        if "conflict" in s:
            return "conflict"
        if "unknown" in s:
            return "unverified"
        return "verified"


def _unrounded(value: Decimal, claim: FigureClaim) -> Decimal:
    """The recomputed raw figure in the claim's unit and scale (percent ×100, currency/count ÷ scale)."""
    if claim.unit == "percent":
        return value * 100
    if claim.unit in ("currency", "count"):
        return value / Decimal(claim.scale)
    return value


def _scope_key(claim: FigureClaim) -> tuple:
    return (
        claim.measure,
        claim.entity,
        period_months(claim.period) or claim.period,
        period_months(claim.compare_period) or claim.compare_period,
        (claim.currency or "").upper(),
        claim.unit == "currency",
    )


def _check_provenance(
    out: _Claim, claim: FigureClaim, entries: list[_Entry], rows_idx: list[int]
) -> None:
    cols = claim.scope_columns
    for entry, ref, i in zip(entries, claim.operands, rows_idx):
        prov = sql_provenance(entry.sql or "")
        if not prov.ok:
            out.add("provenance", "unknown", f"cannot trace the figure: {prov.why}")
            return
        rel = (entry.relations or {}).get(prov.table)
        rel = rel if isinstance(rel, dict) else {}
        kind = rel.get("kind")
        if kind not in ("r", "p"):
            out.add(
                "provenance",
                "unknown",
                "the query does not read a plain table (a view can relabel rows)"
                if kind
                else "the kind of the table read is unknown",
            )
            return
        if not prov.referenced <= set(rel.get("columns") or ()):
            # e.g. Postgres attribute notation t.fn calls fn(t): it looks like a column but is not one
            out.add(
                "provenance",
                "unknown",
                "the query mentions a name that is not a column of the table",
            )
            return
        if list(prov.names) != list(entry.output.get("columns") or []):
            out.add(
                "provenance",
                "unknown",
                "the result columns do not match the query's projection",
            )
            return
        value_src = prov.outputs.get(ref.column)
        if value_src is None:
            out.add(
                "provenance",
                "unknown",
                f"column {ref.column} is not a base column or a plain aggregate of one",
            )
            return
        if value_src[0] == "count" and claim.unit != "count":
            out.add("provenance", "unknown", "a COUNT is only a count")
            return
        scope_src: set[str] = set()
        for c in cols.named():
            o = prov.outputs.get(c)
            if o is None or o[0] != "column":
                out.add(
                    "provenance",
                    "unknown",
                    f"scope column {c} is not a bare base column (computed or relabelled)",
                )
                return
            scope_src.add(o[1])
        if not prov.filter_columns <= scope_src:
            out.add(
                "provenance",
                "unknown",
                "the query filters on columns outside the claimed scope",
            )
            return
        if prov.aggregated and not prov.group_columns <= scope_src:
            out.add(
                "provenance",
                "unknown",
                "the query groups by columns outside the claimed scope",
            )
            return
        rows = entry.output.get("rows") or []
        if entry.output.get("truncated"):
            out.add("provenance", "unknown", "the query result was truncated")
            return
        named = cols.named()
        if named:
            key = tuple(rows[i].get(c) for c in named)
            if sum(1 for r in rows if tuple(r.get(c) for c in named) == key) != 1:
                out.add(
                    "provenance",
                    "unknown",
                    "the row is not the only one for its scope (a partial figure)",
                )
                return
    out.add("provenance", "pass", "every figure traces to a base column of one table")


def _operand_measures(claim: FigureClaim) -> list[str] | None:
    """The measure each operand must be, from the claimed KPI; None when the claim does not say."""
    n = len(claim.operands)
    if claim.op in ("value", "sum"):
        return [claim.measure] * n
    if claim.op in ("change", "change_pct"):
        base = claim.measure.removesuffix(
            "_change_pct" if claim.op == "change_pct" else "_change"
        )
        return None if base == claim.measure else [base] * n
    formula = KPI_FORMULAS.get(claim.measure)
    if formula is None or formula[0] != claim.op:
        return None
    return list(formula[1])


def _describe(src: tuple[str, ...]) -> str:
    if src[0] == "column":
        return f"column {src[1]}"
    if src[0] == "agg":
        return f"{src[1]}({src[2]})"
    return f"COUNT({src[1]})"


def _check_authority(
    out: _Claim,
    ctx: ServerContext,
    claim: FigureClaim,
    entries: list[_Entry],
    rows: list[dict[str, Any]],
    lookup: MeasureLookup,
) -> list[measures_mod.MeasureDefinition] | None:
    """Each operand comes from where its measure is authoritative. Returns the definitions when that holds.

    A mismatch fails the claim: a figure read from another table, column or aggregation is a different figure under
    the measure's name (a budget presented as actuals), not a second opinion to review.
    """
    names = _operand_measures(claim)
    if names is None:
        out.add(
            "authority",
            "unknown",
            f"no authoritative definition for {claim.measure} (its operands' measures are not known)",
        )
        return None
    defs = [lookup(ctx, m) for m in names]
    missing = sorted({m for m, d in zip(names, defs) if d is None})
    if missing:
        out.add(
            "authority",
            "unknown",
            f"no authoritative definition for {', '.join(missing)}",
        )
        return None
    if not any(c.name == "provenance" and c.status == "pass" for c in out.checks):
        out.add(
            "authority",
            "unknown",
            "the query's provenance is not established, so it cannot be matched to the definition",
        )
        return None
    cols = claim.scope_columns
    for entry, ref, row, d in zip(entries, claim.operands, rows, defs):
        assert d is not None
        prov = sql_provenance(entry.sql or "")
        if not entry.database:
            out.add("authority", "unknown", "the database the query ran on is unknown")
            return None
        if entry.database.casefold() != d.database.casefold():
            out.add(
                "authority",
                "fail",
                f"{d.measure} is authoritative in database {d.database}, not {entry.database}",
            )
            return None
        if prov.table.count(".") != 1:
            out.add(
                "authority",
                "unknown",
                "the query does not name the table as schema.table",
            )
            return None
        if prov.table != d.table:
            out.add(
                "authority",
                "fail",
                f"{d.measure} is authoritative in {d.table}, the query reads {prov.table}",
            )
            return None
        src = prov.outputs[ref.column]
        if d.aggregation == "SUM":
            ok = src in (("column", d.value_column), ("agg", "SUM", d.value_column))
        else:
            ok = src == ("count", d.value_column)
        if not ok:
            out.add(
                "authority",
                "fail",
                f"{d.measure} is {d.aggregation}({d.value_column}) of {d.table}; the cell is {_describe(src)}",
            )
            return None
        for role in ("entity", "period", "currency", "measure"):
            c = getattr(cols, role)
            if not c:
                continue
            declared = d.scope_columns(role)
            if prov.outputs[c][1] not in declared:
                out.add(
                    "authority",
                    "fail",
                    f"the {role} of {d.measure} is "
                    + (
                        f"held in {', '.join(declared)}"
                        if declared
                        else "not a column of its table"
                    )
                    + f", the claim reads it from {prov.outputs[c][1]}",
                )
                return None
        if d.measure_column:
            if not cols.measure:
                out.add(
                    "authority",
                    "unknown",
                    f"{d.table} holds several measures and no measure column is named",
                )
                return None
            if row.get(cols.measure) != d.measure_member:
                out.add(
                    "authority",
                    "fail",
                    f"the row is {row.get(cols.measure)!r}, not {d.measure} ({d.measure_member!r})",
                )
                return None
        if claim.op not in ("ratio", "change_pct") and claim.unit != d.unit:
            out.add(
                "authority",
                "fail",
                f"{d.measure} is a {d.unit} figure, the claim states a {claim.unit}",
            )
            return None
        if (
            d.currency
            and claim.unit == "currency"
            and (claim.currency or "").upper() != d.currency
        ):
            out.add(
                "authority",
                "fail",
                f"{d.measure} is in {d.currency}, the claim states {claim.currency}",
            )
            return None
    out.add(
        "authority",
        "pass",
        "every operand is read where its measure is authoritative: "
        + ", ".join(
            sorted(
                {
                    f"{d.measure}={d.aggregation}({d.table}.{d.value_column})"
                    for d in defs
                    if d
                }
            )
        ),
    )
    return defs  # type: ignore[return-value]


def _check_claim(
    ctx: ServerContext,
    run: RunEvidence,
    claim: FigureClaim,
    fetch_doc: DocFetcher,
    lookup: MeasureLookup,
) -> _Claim:
    out = _Claim(claim)
    cols = claim.scope_columns

    # ---- evidence: every operand is a cell of a completed query result of this run
    rows: list[dict[str, Any]] = []
    entries: list[_Entry] = []
    seen: set[tuple[str, int, str]] = set()
    for ref in claim.operands:
        entry = run.get(ref.execution_id)
        if entry is None:
            out.add(
                "evidence",
                "unknown",
                "an operand is not a result of this run (never produced here, or expired)",
            )
            return out
        if entry.capability_id != "data.sql_read":
            out.add(
                "evidence",
                "fail",
                f"operand from {entry.capability_id}: only query results can ground a figure",
            )
            return out
        data_rows = entry.output.get("rows") or []
        if ref.row >= len(data_rows) or ref.column not in data_rows[ref.row]:
            out.add(
                "evidence",
                "fail",
                f"row {ref.row} / column {ref.column} is not in that result",
            )
            return out
        key = (ref.execution_id, ref.row, ref.column)
        if key in seen:
            out.add("semantics", "fail", "the same cell is counted twice")
            return out
        seen.add(key)
        rows.append(data_rows[ref.row])
        entries.append(entry)
    out.add("evidence", "pass", f"{len(rows)} cell(s) from this run's query results")

    _check_provenance(out, claim, entries, [r.row for r in claim.operands])
    defs = _check_authority(out, ctx, claim, entries, rows, lookup)

    # ---- grounding: recompute in Decimal
    vals = [_dec(r[ref.column]) for r, ref in zip(rows, claim.operands)]
    if any(v is None for v in vals):
        out.add("grounding", "fail", "an operand cell is not a number")
        return out
    v: list[Decimal] = vals  # type: ignore[assignment]
    raw: Decimal | None
    if claim.op == "value":
        raw = v[0]
    elif claim.op == "sum":
        raw = sum(v, Decimal(0))
    elif claim.op in ("difference", "change"):
        raw = v[0] - v[1]
    elif v[1] == 0:
        raw = None
    elif claim.op == "ratio":
        raw = v[0] / v[1]
    else:  # change_pct
        raw = (v[0] - v[1]) / v[1]
    if raw is None:
        out.add("grounding", "fail", "division by zero in the stated derivation")
        return out
    if claim.op == "change_pct" and v[1] < 0:
        out.add(
            "semantics", "unknown", "a % change on a negative base is not meaningful"
        )
    if claim.op in ("change_pct", "ratio") and claim.unit not in ("percent", "ratio"):
        out.add("semantics", "fail", f"a {claim.op} is stated as a percent or a ratio")
    ulp = Decimal(1).scaleb(-claim.decimals)
    unrounded = _unrounded(raw, claim)
    shown = unrounded.quantize(ulp, rounding=ROUND_HALF_UP)
    out.recomputed = shown
    out.raw = raw
    if unrounded != 0 and abs(unrounded) < 10 * ulp:
        out.add(
            "grounding",
            "fail",
            "the stated precision is too coarse for this figure (fewer than two significant digits)",
        )
    elif shown == claim.value:
        out.add(
            "grounding",
            "pass",
            f"recomputed {claim.op} matches at {claim.decimals} decimals",
        )
    else:
        out.add(
            "grounding",
            "fail",
            f"recomputed {claim.op} gives {shown}, the claim states {claim.value}",
        )

    # ---- entity
    fixed_entity = (
        {d.entity for d in defs} if defs and all(d.entity for d in defs) else set()
    )
    if not claim.entity:
        out.add("entity", "unknown", "the claim names no entity")
    elif not cols.entity and fixed_entity:
        # a single-entity warehouse: the definition, not the caller, names the entity of every row
        if fixed_entity == {claim.entity}:
            out.add("entity", "pass", "the authoritative table holds this entity only")
        else:
            out.add(
                "entity",
                "fail",
                f"the authoritative table holds {sorted(fixed_entity)}, not {claim.entity}",
            )
    elif not cols.entity:
        out.add("entity", "unknown", "no entity column named for the evidence")
    else:
        found = {r.get(cols.entity) for r in rows}
        if None in found:
            out.add("entity", "unknown", "an operand has no entity value")
        elif found == {claim.entity}:
            out.add("entity", "pass", "all operands belong to the claimed entity")
        elif claim.entity not in found:
            out.add(
                "entity",
                "fail",
                f"operands belong to {sorted(map(str, found))}, not {claim.entity}",
            )
        else:
            out.add(
                "entity",
                "fail",
                f"operands mix entities {sorted(map(str, found))}; consolidation is not verified by this gate",
            )

    # ---- period
    claim_p = period_months(claim.period)
    if claim_p is None:
        out.add(
            "period",
            "unknown",
            "the claim's period is missing or not a month, quarter or year",
        )
    elif not cols.period:
        out.add("period", "unknown", "no period column named for the evidence")
    else:
        grains = [
            (d.period_dates.get(cols.period) if d else None)
            for d in (defs or [None] * len(rows))
        ]
        op_p = [
            period_months(r.get(cols.period))
            if g is None
            else month_of_date(r.get(cols.period), g)
            for r, g in zip(rows, grains)
        ]
        if any(p is None for p in op_p):
            out.add(
                "period",
                "unknown",
                "an operand's period is not a month, quarter or year",
            )
        elif claim.op == "sum":
            covered = frozenset().union(*op_p)  # type: ignore[arg-type]
            if "month_end" in grains and len(covered) > 1:
                out.add(
                    "period",
                    "fail",
                    "a month-end balance is not summed across months",
                )
            elif not all(p <= claim_p for p in op_p):  # type: ignore[operator]
                out.add("period", "fail", "an operand lies outside the claimed period")
            elif sum(len(p) for p in op_p) != len(covered):  # type: ignore[arg-type]
                out.add("period", "fail", "operand periods overlap (counted twice)")
            elif covered != claim_p:
                out.add(
                    "period",
                    "fail",
                    "the operands do not cover the whole claimed period",
                )
            else:
                out.add("period", "pass", "operands cover exactly the claimed period")
        elif claim.op in ("change", "change_pct"):
            base_p = period_months(claim.compare_period)
            if base_p is not None and op_p[0] == claim_p and op_p[1] == base_p:
                out.add("period", "pass", "current and comparison periods match")
            else:
                out.add(
                    "period",
                    "fail",
                    "operand periods do not match the claim and comparison periods",
                )
        elif all(p == claim_p for p in op_p):
            out.add("period", "pass", "operand periods equal the claimed period")
        else:
            out.add("period", "fail", "an operand is from another period")

    # ---- currency (whenever a currency column is named, and always for currency figures and ratios)
    needs_currency = claim.unit == "currency" or claim.op in ("ratio", "change_pct")
    if cols.currency:
        cur = {str(r.get(cols.currency) or "").upper() for r in rows}
        if "" in cur:
            out.add(
                "currency",
                "unknown",
                "an operand has no currency value (e.g. a subtotal row)",
            )
        elif len(cur) > 1:
            out.add(
                "currency",
                "fail",
                f"operands mix currencies {sorted(cur)} without FX evidence",
            )
        elif claim.unit == "currency" and cur != {(claim.currency or "").upper()}:
            out.add(
                "currency",
                "fail",
                f"evidence is in {sorted(cur)}, the claim states {claim.currency}",
            )
        else:
            out.add("currency", "pass", "one currency throughout")
    elif defs and all(d.currency for d in defs):
        # the semantic layer declares the value columns' currency (e.g. amount_usd next to a local-currency column)
        cur = {d.currency for d in defs}
        if len(cur) > 1:
            out.add(
                "currency",
                "fail",
                f"operands are in {sorted(map(str, cur))} without FX evidence",
            )
        else:
            out.add("currency", "pass", f"the authoritative columns are in {cur.pop()}")
    elif needs_currency:
        out.add("currency", "unknown", "no currency column named for the evidence")

    # ---- KPI semantics
    if not cols.measure:
        if defs and all(d.measure_column is None for d in defs):
            out.add(
                "semantics",
                "pass",
                "each operand is its measure's authoritative column: "
                + ", ".join(d.measure for d in defs),
            )
        else:
            out.add("semantics", "unknown", "no measure column named for the evidence")
    else:
        measures = [str(r.get(cols.measure)) for r in rows]
        if any(r.get(cols.measure) is None for r in rows):
            out.add("semantics", "unknown", "an operand has no measure value")
        elif claim.op in ("value", "sum"):
            ok: bool | None = all(m == claim.measure for m in measures)
            expect = f"{claim.measure} only"
        elif claim.op in ("change", "change_pct"):
            base = claim.measure.removesuffix(
                "_change_pct" if claim.op == "change_pct" else "_change"
            )
            ok = base != claim.measure and measures == [base, base]
            expect = f"{claim.measure} = {claim.op} of {base}"
        else:
            formula = KPI_FORMULAS.get(claim.measure)
            if formula is None:
                ok, expect = None, ""
            else:
                ok = formula[0] == claim.op and tuple(measures) == formula[1]
                expect = f"{claim.measure} = {formula[0]}{formula[1]}"
        if ok is None:
            out.add("semantics", "unknown", f"{claim.measure} has no known formula")
        elif ok:
            out.add("semantics", "pass", expect)
        else:
            out.add(
                "semantics",
                "fail",
                f"operand measures {measures} do not fit {expect}",
            )

    # ---- version: one database snapshot
    snaps = {e.snapshot for e in entries}
    if None in snaps:
        out.add("version", "unknown", "the database snapshot of an operand is unknown")
    elif len(snaps) > 1:
        out.add(
            "version",
            "unknown",
            "operands were read from different database snapshots; a load in between cannot be ruled out",
        )
    else:
        out.add("version", "pass", "one database snapshot")

    # ---- documents (interpretation only; they never verify the number)
    for doc in claim.documents:
        try:
            hit = fetch_doc(ctx, doc.chunk_id)
        except DocumentsUnavailable:
            out.add("document", "unknown", "document knowledge is not switched on here")
            continue
        if hit is None:
            out.add("document", "fail", "a cited passage is not available to this user")
            continue
        text = getattr(hit, "text", "") or ""
        if _norm_ws(doc.quote) not in _norm_ws(text):
            out.add(
                "document",
                "fail",
                "the cited passage does not contain the quoted words",
            )
            continue
        eff = getattr(hit, "effective_date", None)
        if eff and claim_p:
            try:
                eff_d = date.fromisoformat(str(eff)[:10])
            except ValueError:
                eff_d = None
            if eff_d and (eff_d.year, eff_d.month) > max(claim_p):
                out.add(
                    "document",
                    "conflict",
                    f"the passage takes effect {eff_d}, after the claimed period",
                )
                continue
        if doc.states_value:
            half = Decimal(1).scaleb(-claim.decimals) / 2
            if not any(abs(n - claim.value) <= half for n in _numbers(doc.quote)):
                out.add(
                    "document",
                    "conflict",
                    "the passage states a different figure than the data",
                )
                continue
        out.add("document", "pass", "passage readable, quoted, in effect")
    return out


def verify(
    ctx: ServerContext,
    run: RunEvidence,
    claims: list[FigureClaim],
    *,
    fetch_doc: DocFetcher | None = None,
    measures: MeasureLookup | None = None,
) -> VerificationResult:
    fetch = fetch_doc or _default_doc_fetcher
    lookup = measures or measures_mod.lookup
    with run.lock:
        checked = [_check_claim(ctx, run, c, fetch, lookup) for c in claims]

        # consistency: claims on one scope must rest on one figure — in this call and across this run's earlier calls.
        # Each claim was already checked against its own evidence; two sources (or two queries) that disagree surface
        # here as a conflict.
        groups: dict[tuple, list[_Claim]] = {}
        for cl in checked:
            # a figure read from where its measure is not authoritative is not a figure of that measure: it fails on
            # its own and does not put the authoritative figure in conflict
            off_source = any(
                k.name == "authority" and k.status == "fail" for k in cl.checks
            )
            if cl.raw is not None and not off_source:
                groups.setdefault(_scope_key(cl.c), []).append(cl)
        for key, same in groups.items():
            figures = {cl.raw for cl in same}
            earlier = run.figures.get(key)
            if earlier is not None:
                figures.add(earlier)
            if len(figures) > 1:
                for cl in same:
                    cl.add(
                        "consistency",
                        "conflict",
                        "another claim on the same scope in this run rests on a different figure",
                    )
            elif earlier is None and all(cl.status() == "verified" for cl in same):
                run.figures[key] = same[0].raw  # type: ignore[assignment]

    results = [
        ClaimResult(
            claim_id=cl.c.claim_id,
            status=cl.status(),
            recomputed=str(cl.recomputed) if cl.recomputed is not None else None,
            checks=cl.checks,
        )
        for cl in checked
    ]
    summary = {
        s: sum(1 for r in results if r.status == s)
        for s in ("verified", "failed", "conflict", "unverified")
    }
    if summary["failed"]:
        state: VerificationState = "rejected"
    elif summary["conflict"]:
        state = "needs_review"
    elif summary["verified"] == 0:
        state = "unverified"
    elif summary["verified"] == len(results):
        state = "verified"
    else:
        state = "partially_verified"
    return VerificationResult(
        verification_id=new_id(),
        trace_id=ctx.trace_id,
        state=state,
        publishable_as_verified=state == "verified",
        claims=results,
        summary=summary,
    )


def claim_ref(claim_id: str) -> str:
    """How a claim is named in the stored record: a hash, so a figure typed into an id is never stored."""
    return hashlib.sha256(claim_id.encode()).hexdigest()[:12]


class LabelError(Exception):
    """A result was about to be shown with a stronger label than its verification allows."""


def assert_label(result: VerificationResult, label: str) -> None:
    """Only a ``verified`` result may carry the label ``verified``; any other state shows as itself."""
    if label == "verified" and result.state != "verified":
        raise LabelError(f"a {result.state} result cannot be published as verified")
    if label != result.state and label != "verified":
        raise LabelError(f"label {label!r} does not match state {result.state!r}")
