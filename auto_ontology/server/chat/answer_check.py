"""The label a chat answer carries: which of its figures were checked against the data (spec 1.3, D3).

After the agent has answered a data question, its figures are checked in code, in the person's own chat turn:

1. **Strict figure check** (``server/grounding.py``) of the whole answer against the typed result rows: a figure
   with the wrong sign, unit, scale or digits is unchecked (the answer writer already removed such sentences).
2. **Registered metrics** (spec 1.2): a result column that is a plain sum or count of a registered metric's
   authoritative column, on a row whose month is known, is read again from the authoritative table
   (``data.sql_read``: a statement the server compiles from the registry, never model-written; ADR-14 allows a
   checked statement in the person's own data turn) and the figure as the answer writes it is put to the Finance
   Verification Gate (``finance.verify``: recomputed, authority, entity, period, currency, data version).

The label is one of: **checked** (every figure of the answer verified), **partly** (the verified figures listed),
or nothing. Each checked figure carries its metric, metric version, source table and period. A changed figure in the
warehouse no longer equals the answer's figure, so the label disappears.

The label travels inside the stored answer as a fenced block (```` ```answer-check ```` with JSON), like the chart
fences: the browser shows it and strips it; exports and the conversation history strip it (:func:`strip`).
"""

from __future__ import annotations

import calendar
import json
import logging
import re
from decimal import Decimal
from typing import Any

logger = logging.getLogger(__name__)

FENCE = "answer-check"
_BLOCK = re.compile(r"\n*```answer-check\n.*?\n```\s*", re.S)
_FIGURE = re.compile(
    r"(?P<num>\d[\d,]*(?:\.(?P<dec>\d+))?)\s?(?P<scale>bn|mn|mln|thousand|million|billion|[kKmMbB])?(?![A-Za-z])"
)
_SCALES = {
    "k": 1_000,
    "thousand": 1_000,
    "m": 1_000_000,
    "mn": 1_000_000,
    "mln": 1_000_000,
    "million": 1_000_000,
    "b": 1_000_000_000,
    "bn": 1_000_000_000,
    "billion": 1_000_000_000,
}
MAX_ROWS = 12


def strip(text: str | None) -> str:
    """The answer without its label block."""
    return _BLOCK.sub("\n", text or "").rstrip() if text else (text or "")


def attach(text: str, check: dict[str, Any] | None) -> str:
    if not check:
        return text
    return (
        f"{text.rstrip()}\n\n```{FENCE}\n{json.dumps(check, ensure_ascii=False)}\n```"
    )


def _period_of_date(value: Any) -> str | None:
    s = str(value or "")
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    return f"{m[1]}-{m[2]}" if m else None


def _row_period(sql: str, row: dict[str, Any], period_column: str) -> str | None:
    """The month a result row is for: a column of the row read from the period column, else the query's own
    condition on it (one month)."""
    try:
        import sqlglot  # noqa: PLC0415
        from sqlglot import exp  # noqa: PLC0415

        tree = sqlglot.parse_one(sql or "", read="postgres")
    except Exception:  # noqa: BLE001
        return None
    sel = tree if isinstance(tree, exp.Select) else tree.find(exp.Select)
    if sel is None:
        return None
    for e in sel.expressions:
        cols = [c.name.lower() for c in e.find_all(exp.Column)]
        if cols == [period_column] and e.alias_or_name in row:
            p = _period_of_date(row[e.alias_or_name])
            if p:
                return p
    where = sel.args.get("where")
    if where is None:
        return None
    months = set()
    for cond in where.find_all(exp.EQ, exp.Between, exp.GTE, exp.GT, exp.LTE, exp.LT):
        col = cond.this
        if not isinstance(col, exp.Column) or col.name.lower() != period_column:
            continue
        for lit in cond.find_all(exp.Literal):
            p = _period_of_date(lit.this)
            if p:
                months.add(p)
    return months.pop() if len(months) == 1 else None


def _written(fig_raw: str) -> tuple[Decimal, int, int] | None:
    """(value as written, scale, decimals) of a figure as the answer writes it: '$110.6M' -> (110.6, 1e6, 1)."""
    m = _FIGURE.search(fig_raw)
    if not m:
        return None
    scale = _SCALES.get((m["scale"] or "").lower(), 1)
    return Decimal(m["num"].replace(",", "")), scale, len(m["dec"] or "")


def _bounds(period: str, grain: str) -> str:
    y, mo = int(period[:4]), int(period[5:7])
    d = 1 if grain == "month_start" else calendar.monthrange(y, mo)[1]
    return f"{y:04d}-{mo:02d}-{d:02d}"


def build(
    *,
    tenant: Any,
    gw: Any,
    turn: Any,
    question: str,
    answer: str,
    sql: str,
    rows: list[dict[str, Any]],
    measures: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """The label for one chat answer, or None (no figure could be checked)."""
    from auto_ontology.retrieval.text_to_sql import answer_from_rows as afr  # noqa: PLC0415
    from auto_ontology.server import grounding  # noqa: PLC0415

    if not rows or not answer or gw is None or turn is None:
        return None
    text = strip(answer)
    figures = grounding.parse(text).figures
    if not figures:
        return None
    cols = list(rows[0].keys())
    plain = measures if measures is not None else afr._plain_measures(tenant.tenant_id)  # noqa: SLF001
    units = afr.column_units(sql, cols, tenant.tenant_id, question, measures=plain)
    bad = set(grounding.ungrounded(text, afr.evidence(rows, units, question)))
    mets = afr.column_metrics(sql, plain, question)
    used: set[int] = set()
    claims, meta = [], []
    for col, m in mets.items():
        if not m.get("period_columns") or not m.get("period_dates"):
            continue  # no month to check the figure for
        pcol = m["period_columns"][0]
        grain = m["period_dates"].get(pcol)
        for row in rows[:MAX_ROWS]:
            v = row.get(col)
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                continue
            period = _row_period(sql, row, pcol)
            if not period:
                continue
            want = (
                "USD"
                if m["unit"] == "currency" and m.get("currency") == "USD"
                else m.get("currency")
            )
            for i, f in enumerate(figures):
                if (
                    i in used
                    or f.raw in bad
                    or (f.sign == -1)
                    or (f.unit != want if m["unit"] == "currency" else f.unit)
                ):
                    continue
                if abs(f.value - abs(float(v))) > f.res / 2 * (1 + 1e-9) + 1e-9:
                    continue
                w = _written(f.raw)
                if w is None:
                    continue
                used.add(i)
                value_col = m["value_column"] if m["aggregation"] == "SUM" else "n"
                agg = (
                    f"sum({m['value_column']})"
                    if m["aggregation"] == "SUM"
                    else "count(*)"
                )
                stmt = (
                    f"select {pcol}, {agg} as {value_col} from {m['table']} "
                    f"where {pcol} = '{_bounds(period, grain)}' group by {pcol}"
                )
                r = gw.invoke(
                    turn,
                    "data.sql_read",
                    {
                        "sql": stmt,
                        "purpose": "check a chat answer's figure against its registered metric",
                    },
                )
                if r.status != "completed" or not (r.output or {}).get("rows"):
                    continue
                claim = {
                    "claim_id": f"c{len(claims) + 1}",
                    "measure": m["measure"],
                    "value": str(w[0]),
                    "decimals": w[2],
                    "scale": w[1],
                    "unit": "currency" if m["unit"] == "currency" else "count",
                    "entity": tenant.display_name,
                    "period": period,
                    "operands": [
                        {"execution_id": r.execution_id, "row": 0, "column": value_col}
                    ],
                    "scope_columns": {"period": pcol},
                }
                if m["unit"] == "currency":
                    claim["currency"] = m.get("currency")
                claims.append(claim)
                meta.append(
                    {
                        "text": f.raw,
                        "metric": m["measure"],
                        "metric_name": m.get("name"),
                        "version": m.get("version"),
                        "source_table": m["table"],
                        "period": period,
                        "unit": m["unit"],
                        "currency": m.get("currency"),
                    }
                )
                break
    if not claims:
        return None
    res = gw.invoke(turn, "finance.verify", {"claims": claims})
    if res.status != "completed" or not res.output:
        return None
    out = res.output if isinstance(res.output, dict) else res.output.model_dump()
    status = {c["claim_id"]: c["status"] for c in out.get("claims", [])}
    checked = [
        {**meta[i], "verification_id": out.get("verification_id")}
        for i, c in enumerate(claims)
        if status.get(c["claim_id"]) == "verified"
    ]
    if not checked:
        return None
    done = {c["text"] for c in checked}
    unchecked = [f.raw for f in figures if f.raw not in done]
    return {
        "state": "checked" if not unchecked else "partly",
        "figures": checked,
        "unchecked": unchecked,
    }
