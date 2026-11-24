# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""The answer itself, written after the query has run.

The text the SQL step writes is composed before the query runs, so it can only describe the query ("this
gives the headline figures …"), never the figures. This step reads the rows that came back, formats every
value in code (money in its own currency, shares as 5.2%, changes of shares in pp, dates as 30 Nov 2026, counts with
separators), and has a fast model say the answer in one to three sentences using only those values.

Units and currencies (spec 1.3, D5): a column that is a registered metric (``auto_ontology/server/metrics``: the
query sums or counts the metric's authoritative column) takes the metric's unit and currency; otherwise the column's
own name says it (a currency code such as ``_aed``, a count, a share, a physical unit). Money is never given a
currency it does not have: ``amount_local`` is written without a symbol, ``credit_limit_aed`` as AED, and a count of
invoices is a count.

The check (spec 1.3, D4): every figure of the text is checked by the strict figure check of tile analyses
(``auto_ontology/server/grounding.py``: sign, unit, scale and digits) against the typed result rows. The text is
asked for once more; a sentence whose figure still fails is removed, and when nothing is left the caller keeps the
earlier text.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

_MONEY = re.compile(r"usd|amount|balance|ecl|exposure|outstanding|\bead\b|loss|provision|aed|sar|limit|revenue|cost|opex|capex|spend|ebitda|invoice", re.I)
# physical units: written as plain quantities, never as money or a percentage (oil_rate_bpd is not a rate in %)
_UNIT = re.compile(r"\b(bbl|bpd|boe|kboe|mscf|mmscf|mmbtu|tco2e|hours?|kwh|mwh|tonnes?|kg|litres?|liters?|m3|km)\b", re.I)
_SHARE = re.compile(r"ratio|rate|share|pct|percent|coverage|\bpd\b|_pd\b|^pd$|lgd|prob", re.I)
# a count says so (count, number of, n): it wins over every money word ("invoice_count" is not money)
_COUNT_WORD = re.compile(r"\b(count|counts|number|num|nr|cnt|n)\b", re.I)
_COUNT = re.compile(r"count|^n$| n$|accounts|number|stage|days|dpd|customers|loans|invoices|cargoes|wells|orders|events|"
                    r"tickets|injuries|transactions", re.I)
_CHANGE = re.compile(r"\b(change|delta|diff|difference|movement|var|variance)\b", re.I)
_PP = re.compile(r"\b(pp|ppt|pct points?|percentage points?)\b", re.I)
# a currency code in a column name ("credit_limit_aed", "amount_usd")
_CODE = re.compile(r"\b(usd|aed|sar|omr|qar|kwd|bhd|egp|eur|gbp|jpy|chf)\b", re.I)
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
_NUM = re.compile(r"(?<![A-Za-z0-9])[-+]?\d[\d,]*(?:\.\d+)?")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
SYMBOL = {"USD": "$"}


@dataclass(frozen=True)
class Unit:
    """How one column's values are written: money (with its currency, or none known), count, share, pp, quantity or a
    plain number; and, when it is a registered metric, which one."""

    kind: str  # money | count | share | pp | quantity | number
    currency: str | None = None
    label: str | None = None
    metric: str | None = None
    metric_name: str | None = None
    version: int | None = None
    source: str | None = None  # schema.table the metric is authoritative in


def unit_of(column: str) -> Unit:
    """A column's unit from its own name (a registered metric's unit wins over this: :func:`column_units`)."""
    name = column.replace("_", " ").lower()  # exposure_weighted_pd_12m -> words, so \bpd\b matches
    code = _CODE.search(name)
    if _PP.search(name):
        return Unit("pp")
    if _SHARE.search(name) and _CHANGE.search(name) and not re.search(r"\b(pct|percent)\b", name):
        return Unit("pp")  # a change of a share is in percentage points
    if _UNIT.search(name) and not re.search(r"\b(pct|percent|share|usd)\b", name):
        return Unit("quantity", label=_UNIT.search(name).group(1))  # type: ignore[union-attr]
    if _SHARE.search(name):
        return Unit("share")
    if _COUNT_WORD.search(name) and not re.search(r"\b(amount|value|usd)\b", name):
        return Unit("count")
    if _COUNT.search(name) and not _MONEY.search(name.replace("account", "").replace("invoices", "")):
        return Unit("count")
    if _MONEY.search(name) or code:
        # the currency is the column's own (a code in its name); "local" or no code: no currency is invented
        return Unit("money", currency=code.group(1).upper() if code and "local" not in name else None)
    return Unit("number")


def money(x: float, currency: str | None = None) -> str:
    """As the dashboard writes money: $8.73M, $182.3M, AED 5.00M; with no known currency the figure alone (1.25M)."""
    a, sign = abs(x), "−" if x < 0 else ""
    sym = SYMBOL.get(currency or "", f"{currency} " if currency else "")
    for div, unit in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            n = a / div
            return f"{sign}{sym}{n:.2f}{unit}" if n < 10 else f"{sign}{sym}{n:,.1f}{unit}"
    return f"{sign}{sym}{a:,.2f}"


def _money(x: float) -> str:  # kept for callers that format US dollars
    return money(x, "USD")


def rows_of(sql_response: Any) -> list[dict[str, Any]]:
    """The executed result as records (it usually arrives as a one-item list holding a JSON string)."""
    v = sql_response
    if isinstance(v, list) and len(v) == 1 and isinstance(v[0], str):
        v = v[0]
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return []
    if isinstance(v, dict):
        v = [v]
    return [r for r in v if isinstance(r, dict)] if isinstance(v, list) else []


def share_scale(values: list[Any]) -> str | None:
    """How a share column is stored, judged on the whole column (never per value: -1.1 and -3.9 in one column are both
    percentages). 'fraction' when every number is within ±1.5 (0.052 = 5.2%), 'percent' when any is larger, None
    when the column holds no numbers."""
    nums = []
    for v in values:
        if isinstance(v, bool) or v is None or v == "":
            continue
        try:
            nums.append(abs(float(v)))
        except (TypeError, ValueError):
            continue
    if not nums:
        return None
    return "fraction" if max(nums) <= 1.5 else "percent"


def fmt(column: str, v: Any, scale: str | None = None, unit: Unit | None = None, signed: bool = False) -> str:
    """One value as a person reads it, by its column's unit (``unit``, else judged by the column's name; a share by its
    column's scale). ``signed``: a change column's rise is written with its + (the evidence of the figure check)."""
    if signed and isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 and _CHANGE.search(column.replace("_", " ")):
        return "+" + fmt(column, v, scale, unit)
    if v is None or v == "":
        return "—"
    if isinstance(v, (date, datetime)):
        v = v.isoformat()
    if isinstance(v, str):
        if _DATE.match(v):
            y, m, d = int(v[:4]), int(v[5:7]), int(v[8:10])
            return f"{d} {MONTHS[m - 1]} {y}"
        try:
            v = float(v)
        except ValueError:
            return v
    if isinstance(v, bool):
        return "yes" if v else "no"
    if not isinstance(v, (int, float)):
        return str(v)
    x = float(v)
    u = unit or unit_of(column)
    if u.kind == "quantity":
        if x == int(x) or abs(x) >= 1000:
            return f"{int(round(x)):,}"
        return f"{x:,.1f}" if abs(x) >= 100 else f"{x:,.2f}"
    if u.kind in ("share", "pp"):
        as_fraction = scale == "fraction" if scale else abs(x) <= 1.5
        if u.kind == "pp" and _PP.search(column.replace("_", " ")):
            as_fraction = False  # a column that says pp holds percentage points already
        n = x * 100 if as_fraction else x
        return f"{n:+.1f} pp" if u.kind == "pp" else f"{n:.1f}%"
    if u.kind == "count":
        return f"{int(round(x)):,}" if x == int(x) else f"{x:,.1f}"
    if u.kind == "money":
        return money(x, u.currency)
    return f"{int(x):,}" if x == int(x) else f"{x:,.2f}"


def label(column: str) -> str:
    """total_outstanding_balance_usd -> Total outstanding balance (USD)."""
    words = column.replace("_", " ").strip()
    unit = ""
    if words.lower().endswith(" usd"):
        words, unit = words[:-4], " (USD)"
    words = re.sub(r"\b(ecl|ead|pd|lgd|dpd|ifrs|id|gcc)\b", lambda m: m.group(1).upper(), words, flags=re.I)
    words = re.sub(r"\bstage(\d)", r"stage \1", words, flags=re.I)
    return (words[:1].upper() + words[1:]) + unit


_LABEL_COL = re.compile(r"^(metric|measure|name|label|kpi|item|indicator)$", re.I)


def _row_text(r: dict[str, Any], scales: dict[str, str | None] | None = None,
              units: dict[str, Unit] | None = None, signed: bool = False) -> str:
    """One row as text. A row of the long form (metric = 'Total ECL (USD)', value = 182265761.42) formats its value by
    the metric's name, so a count is not written as money and a ratio not as dollars."""
    key = next((k for k in r if _LABEL_COL.match(k) and isinstance(r[k], str)), None)
    parts = []
    for k, v in r.items():
        name = f"{r[key]} {k}" if key and k != key and not isinstance(v, str) else k
        sc = (scales or {}).get(k) if not key else None
        u = (units or {}).get(k) if not key else None
        parts.append(f"{label(k)} = {fmt(name, v, sc, u, signed)}" if k != key else f"{label(k)} = {v}")
    return "; ".join(parts)


def facts(rows: list[dict[str, Any]], limit: int = 25, units: dict[str, Unit] | None = None,
          signed: bool = False) -> str:
    out = []
    cols = list(rows[0].keys()) if rows else []
    scales = {c: share_scale([r.get(c) for r in rows]) for c in cols if _SHARE.search(c.replace("_", " ").lower())}
    for i, r in enumerate(rows[:limit], 1):
        out.append(f"Row {i}: " + _row_text(r, scales, units, signed))
    if len(rows) > limit:
        out.append(f"(and {len(rows) - limit} more rows)")
    return "\n".join(out)


# --------------------------------------------------------------------------- units from the metric registry

_TENANT: str | None = None


def set_tenant(tenant_id: str | None) -> None:
    """The organisation of the question being answered (set by the chat worker for one run, like the model pick)."""
    global _TENANT
    _TENANT = tenant_id


def _plain_measures(tenant_id: str | None) -> list[dict[str, Any]]:
    """The organisation's registered metrics that are a plain sum or count of one warehouse column, with name and
    version (the same set the verification gate checks against)."""
    if not tenant_id:
        return []
    try:
        from auto_ontology.server.metrics import measures as gen  # noqa: PLC0415
        from auto_ontology.server.metrics import registry  # noqa: PLC0415

        tenant = registry.tenant_by_id(tenant_id)
        if tenant is None:
            return []
        org = registry.for_tenant(tenant)
        out = []
        for d in gen.measure_dicts(org):
            v = org.current(d["measure"])
            out.append({**d, "name": v.metric.name if v else d["measure"], "version": v.version if v else None})
        return out
    except Exception:  # noqa: BLE001 — without the registry, units come from the column names
        logger.warning("metric registry unavailable for units", exc_info=True)
        return []


def column_metrics(sql: str, measures: list[dict[str, Any]], question: str = "") -> dict[str, dict[str, Any]]:
    """Result column -> the registered metric it is (``SUM(<metric column>)`` or ``COUNT(*)`` of the metric's table,
    read from the executed SQL). A column read from another table, or computed otherwise, is no metric."""
    try:
        import sqlglot  # noqa: PLC0415
        from sqlglot import exp  # noqa: PLC0415

        tree = sqlglot.parse_one(sql or "", read="postgres")
    except Exception:  # noqa: BLE001
        return {}
    sel = tree if isinstance(tree, exp.Select) else tree.find(exp.Select)
    if sel is None:
        return {}
    tables = {f"{t.db}.{t.name}".lower() for t in tree.find_all(exp.Table) if t.db}
    q = (question or "").lower()
    out: dict[str, dict[str, Any]] = {}
    for e in sel.expressions:
        alias = e.alias_or_name
        inner = e.unalias()
        cands = []
        for m in measures:
            if m["table"] not in tables:
                continue
            if m["aggregation"] == "SUM" and isinstance(inner, exp.Sum) and isinstance(inner.this, exp.Column) \
                    and inner.this.name.lower() == m["value_column"]:
                cands.append(m)
            elif m["aggregation"] == "COUNT" and isinstance(inner, exp.Count) and isinstance(inner.this, exp.Star) \
                    and len(tables) == 1:
                cands.append(m)
        if cands:
            # several metrics on one column (revenue, allocated revenue): the one the question names, else the first
            cands.sort(key=lambda m: (not (m["measure"].replace("_", " ") in q or str(m["name"]).lower() in q),
                                      m["measure"]))
            out[alias] = cands[0]
    return out


def column_units(sql: str, columns: list[str], tenant_id: str | None = None, question: str = "",
                 measures: list[dict[str, Any]] | None = None) -> dict[str, Unit]:
    """Each result column's unit: the registered metric's when the column is one, else from its name."""
    if measures is None:
        measures = _plain_measures(tenant_id if tenant_id is not None else _TENANT)
    mets = column_metrics(sql, measures, question)
    out = {}
    for c in columns:
        m = mets.get(c)
        if m is None:
            out[c] = unit_of(c)
        elif m["unit"] == "count":
            out[c] = Unit("count", metric=m["measure"], metric_name=m["name"], version=m["version"], source=m["table"])
        else:
            out[c] = Unit("money", currency=m.get("currency"), metric=m["measure"], metric_name=m["name"],
                          version=m["version"], source=m["table"])
    return out


def evidence(rows: list[dict[str, Any]], units: dict[str, Unit], question: str = "") -> Any:
    """The strict figure check's evidence for an answer from these rows: the formatted facts, every raw number with
    its unit (full precision), the count of rows, and the dates and periods the question names (a date is not a
    figure the question may add)."""
    from auto_ontology.server import grounding  # noqa: PLC0415

    ev = grounding.Evidence(facts(rows, units=units, signed=True), counts={len(rows)} if len(rows) > 1 else set())
    cols = list(rows[0].keys()) if rows else []
    scales = {c: share_scale([r.get(c) for r in rows]) for c in cols}
    for r in rows:
        for k, v in r.items():
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                continue
            u = units.get(k) or unit_of(k)
            # a change carries its direction: "fell 10.3%" against a rise is wrong
            sign = (1 if v > 0 else -1 if v < 0 else None) if _CHANGE.search(k.replace("_", " ")) else None
            if u.kind == "money":
                ev.add_value(float(v), u.currency, sign)
            elif u.kind in ("share", "pp"):
                frac = scales.get(k) == "fraction" and not (u.kind == "pp" and _PP.search(k.replace("_", " ")))
                x = float(v) * 100 if frac else float(v)
                ev.add_value(x, "%" if u.kind == "share" else "pp", sign)
            else:
                ev.add_value(float(v), None, sign)
    q = grounding.parse(question or "")
    for _, alts in q.dates:
        for a in alts:
            ev.dates |= a
    ev.dates |= {key for _, key in q.years}
    return ev


class Answer(BaseModel):
    text: str = Field(description="One to three sentences that answer the question with its figures, most important first")


SYSTEM = """You answer a business leader's question about their organisation's data from the result of a query.
Rules:
- Lead with the answer itself: the figures that answer the question, then at most one sentence of context.
- Use ONLY the values in the result, written exactly as they are written there ($182.3M, 5.2%, 30 Nov 2026).
  Never compute, round, add or estimate a new number.
- Plain business language. No talk about the query, the table, SQL or yourself. One to three sentences.
- Never say you cannot draw, show or chart something: the app shows the chart or table under your answer.
- Write dates as 30 Jun 2026, never as 2026-06-30."""


def _sentences(text: str) -> list[str]:
    return [x for x in re.split(r"(?<=[.!?])\s+", text.strip()) if x.strip()]


def checked_text(text: str, ev: Any) -> tuple[str, list[str]]:
    """The text without the sentences whose figures the evidence does not hold, and those figures."""
    from auto_ontology.server import grounding  # noqa: PLC0415

    kept, misses = [], []
    for sentence in _sentences(text):
        bad = grounding.ungrounded(sentence, ev)
        if bad:
            misses += bad
        else:
            kept.append(sentence)
    return " ".join(kept), misses


def write_answer(llm: Any, question: str, sql_response: Any, invoke: Any, *, sql: str = "",
                 tenant_id: str | None = None) -> str | None:
    rows = rows_of(sql_response)
    if not rows:
        return None
    units = column_units(sql, list(rows[0].keys()), tenant_id, question)
    result = facts(rows, units=units)
    ev = evidence(rows, units, question)
    messages = [SystemMessage(content=SYSTEM), HumanMessage(content=f"Question: {question}\n\nResult:\n{result}")]
    best: str | None = None
    for attempt in range(2):
        out = invoke(llm, messages, Answer)
        if out is None or not out.text.strip():
            continue
        text, misses = checked_text(out.text.strip(), ev)
        if not misses:
            return text
        logger.info("Answer used figures the result does not hold (attempt %d): %s", attempt + 1, misses)
        if text and (best is None or len(text) > len(best)):
            best = text
        messages = messages[:2] + [HumanMessage(content="These figures are not in the result as written: " + ", ".join(misses)
                                                + ". Write it again using only values exactly as the result writes them, "
                                                  "with their unit, scale and direction.")]
    # what is left once every sentence with a figure the rows do not hold is removed (as tile analyses do)
    return best


_CANT = re.compile(r"\b(can(no|')t|cannot|unable to|not able to)\b[^.]*\b(draw|chart|graph|plot|show|visuali[sz]e)", re.I)


def how_note(explanation: str) -> str:
    """How the answer was found, in one sentence: the first sentence of the query's description, unless it is
    about what cannot be shown."""
    text = re.sub(r"^\s*(hi|hello)?[,!]?\s*(\w+ here|it's \w+)\s*[:,.!-]\s*", "", explanation or "", flags=re.I)  # "Noor here: …"
    first = re.split(r"(?<=[.!?])\s+", text.strip(), maxsplit=1)[0]
    if not first or _CANT.search(first) or len(first.split()) < 5:
        return ""
    return first[:1].upper() + first[1:]
