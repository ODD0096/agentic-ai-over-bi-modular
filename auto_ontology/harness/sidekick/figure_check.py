"""Which figures of a Chief of Staff answer were read in this run (review, 19 Nov 2026).

The regular chat checks its answer's figures in code (``server/chat/answer_check``); the Chief of Staff did not, and
its judge was told they had been checked. This is that check for a run: every result the lead and its team read
through the gateway is evidence, with each column's unit (``answer_from_rows.evidence``), and the strict figure check
(``server/grounding``) lists the answer's figures that none of it holds.

A figure that is arithmetic on two figures read — a difference, a sum, a share or a change in percent — is recomputed
here and reported as worked out (``derived``), not as missing (owner, 20 Nov 2026: only a figure that is in nothing the
run read, and is no simple arithmetic on it, sends the answer back for a revision). Nothing is hidden or fixed here.
"""

from __future__ import annotations

import bisect
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

_FENCE = re.compile(r"```.*?```", re.S)
MAX_ROWS_PER_RESULT = 2000
MAX_LISTED = 20
MAX_PAIR_FIGURES = 400  # the distinct evidence figures tried in pairs for a share or a change in percent
MAX_GROUP_KEYS = 30  # a text column with at most this many values is a grouping (entity, status, segment …)


def _rows(value: Any, out: list[dict[str, Any]]) -> None:
    """Every dict with a number in it, wherever it sits in a result (rows of a query, a forecast's lines …)."""
    if isinstance(value, dict):
        if any(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value.values()):
            out.append({str(k): v for k, v in value.items() if not isinstance(v, (dict, list))})
        for v in value.values():
            if isinstance(v, (dict, list)):
                _rows(v, out)
    elif isinstance(value, list):
        for v in value[:MAX_ROWS_PER_RESULT]:
            _rows(v, out)


def _totals(group: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rows of totals a reader may state from rows read: each numeric column summed over all rows, and over the rows
    of each value of a grouping column (budgeting scan, 20 Nov 2026: "383.4 USD m, the sum of ten monthly actuals",
    "38.2 USD m across the four pending requests" are read, not invented)."""
    if len(group) < 2:
        return []
    nums = [c for c in group[0] if all(isinstance(r.get(c), (int, float)) and not isinstance(r.get(c), bool)
                                       for r in group)]
    if not nums:
        return []
    out = [{c: sum(r[c] for r in group) for c in nums}]
    for key in [c for c in group[0] if all(isinstance(r.get(c), str) for r in group)]:
        values = {r[key] for r in group}
        if 1 < len(values) <= MAX_GROUP_KEYS:
            for v in values:
                rows = [r for r in group if r[key] == v]
                if len(rows) > 1:
                    out.append({c: sum(r[c] for r in rows) for c in nums})
    return out


def _question_figures(question: str, ev: Any) -> None:
    """The person's own figures, also as an amount in thousands, millions or billions ("4 million USD" in the question
    is "4 USD m" in an answer whose figures are in millions, as the data's are)."""
    from auto_ontology.server import grounding  # noqa: PLC0415

    for f in grounding.parse(question or "").figures:
        if f.scaled and f.value:
            for scale in (1e3, 1e6, 1e9):
                if f.value >= scale:
                    ev.add_value(f.value / scale, f.unit, f.sign)


def evidence(results: list[Any], question: str = "") -> Any:
    """The evidence of a run: each result's numbers with the unit its column name gives, their totals, and the
    question's own figures (the person's input, which an answer may repeat)."""
    from auto_ontology.retrieval.text_to_sql import answer_from_rows as afr  # noqa: PLC0415
    from auto_ontology.server import grounding  # noqa: PLC0415

    ev = grounding.Evidence(question or "")
    _question_figures(question, ev)
    for out in results:
        rows: list[dict[str, Any]] = []
        _rows(out, rows)
        # rows of one shape share their units: group them, so a share column's scale is read across its own rows
        by_shape: dict[tuple[str, ...], list[dict[str, Any]]] = {}
        for r in rows:
            by_shape.setdefault(tuple(sorted(r)), []).append(r)
        for group in by_shape.values():
            units = {c: afr.unit_of(c) for c in group[0]}
            sub = afr.evidence(group + _totals(group), units)
            ev.figures.extend(sub.figures)
            ev.dates |= sub.dates
            ev.idents |= sub.idents
            ev.counts |= sub.counts
            for r in group:  # text values (period labels, names) as text: dates and identifiers
                ev.add_text(" ".join(str(v) for v in r.values() if isinstance(v, str))[:2000])
                _row_unit(r, ev)
    return ev


_VALUE_COLUMNS = ("certified_value", "last_certified_value", "shown_value", "value")


def _row_unit(row: dict[str, Any], ev: Any) -> None:
    """A row that names its own unit (a Company Brain fact: ``unit`` "USD m", "kboe/d" …) gives its values that unit,
    which no column name carries (FF-H3-01: "−53.21 USD m [brain:…]" was read, not missing). A USD amount of a
    million or more is also read in USD m, as finance writes it."""
    from auto_ontology.server import grounding  # noqa: PLC0415

    unit = row.get("unit")
    if not isinstance(unit, str) or not unit.strip():
        return
    parsed = grounding.parse(f"1 {unit}").figures
    u = parsed[0].unit if parsed else None
    for c in _VALUE_COLUMNS:
        v = row.get(c)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            ev.add_value(v, u)
            if unit.strip() == "USD" and abs(v) >= 1e6:
                ev.add_value(v / 1e6, u)


def _tolerance(raw: str) -> float:
    """Half a unit of the last digit as written ("630.0" → 0.05, "1,501" → 0.5)."""
    digits = re.sub(r"[^0-9.]", "", raw.split("(")[0])
    return 0.5 * 10 ** -(len(digits.split(".")[1]) if "." in digits else 0)


def _derived(target: Any, evidence: Any) -> bool:
    """Whether *target* is a difference, sum, share or change in percent of two evidence figures (as written, within
    the rounding of its last digit)."""
    from auto_ontology.server import grounding  # noqa: PLC0415

    # one figure per value and unit (a value read in many rows counts once), so every distinct figure is tried
    seen: dict[tuple[float, Any], Any] = {}
    for f in evidence.figures:
        if f.value:
            seen.setdefault((round(f.value, 6), f.unit), f)
    figs = list(seen.values())
    if target.unit == "%":
        figs = figs[:MAX_PAIR_FIGURES]
        for a in figs:
            for b in figs:
                if a is b or a.unit != b.unit or not b.value:
                    continue
                for v in (a.value / b.value * 100, (a.value - b.value) / b.value * 100):
                    if grounding._match(target, grounding.Figure(target.raw, abs(v), "%"), ignore_sign=True):  # noqa: SLF001
                        return True
        return False
    # a sum or a difference: for each figure a, look up a partner b in the sorted values of its unit
    t, tol = abs(target.value), _tolerance(target.raw) + 1e-9
    by_unit: dict[Any, list[float]] = {}
    for f in figs:
        if target.unit is None or f.unit == target.unit:
            by_unit.setdefault(f.unit, []).append(abs(f.value))
    for vals in by_unit.values():
        vals.sort()
        for x in vals:
            for want in (t - x, x - t, x + t):  # x + b = t, x - b = t, b - x = t
                if want <= 0:
                    continue
                i = bisect.bisect_left(vals, want - tol)
                if i < len(vals) and vals[i] <= want + tol and not (vals[i] == x and abs(2 * x - t) > tol and want != x):
                    return True
    return False


def check(answer: str, results: list[Any], question: str = "") -> dict[str, Any] | None:
    """``{"figures": n, "not_found": [...], "derived": [...]}`` for an answer with figures: *derived* are worked out
    from figures read, *not_found* are in nothing the run read. None without figures or on an error."""
    from auto_ontology.server import grounding  # noqa: PLC0415

    text = _FENCE.sub(" ", answer or "")
    try:
        figures = grounding.parse(text).figures
        if not figures:
            return None
        ev = evidence(results, question)
        bad = grounding.ungrounded(text, ev)
        by_raw = {f.raw: f for f in figures}
        missing = [b for b in bad if b.split(" (")[0] in by_raw]
        # a worked-out figure may be worked on again ("630.0 = 562.0 + 68.0, so 66.3 over": 696.3 − 630.0): each pass
        # adds what it found to the evidence, until nothing more is found (owner, 20 Nov 2026)
        derived: list[str] = []
        todo = list(missing)
        while todo:
            found = [b for b in todo if _derived(by_raw[b.split(" (")[0]], ev)]
            if not found:
                break
            derived += found
            ev.figures.extend(by_raw[b.split(" (")[0]] for b in found)
            todo = [b for b in todo if b not in found]
    except Exception:  # noqa: BLE001 — no label rather than a wrong one
        logger.warning("Chief of Staff figure check failed", exc_info=True)
        return None
    not_found = [b for b in missing if b not in derived]
    return {"figures": len(figures), "not_found": not_found[:MAX_LISTED], "derived": derived[:MAX_LISTED],
            "read": len(results)}
