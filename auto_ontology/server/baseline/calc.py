"""Deterministic baseline arithmetic (Step 05 §3.3, §5): pure functions over canonical contract rows, in ``Decimal``.

Nothing here reads a database or asks a model. Inputs are the warehouse's canonical ``pl_actual`` / ``bs_balance`` /
``driver_actual`` rows (profit-effect sign: income positive, expense negative), the approved budget's lines and the
fiscal calendar; outputs are figures with the arithmetic that produced them. The formulas are the engine's own
subtotals (``modules/budgeting_fpa/engine/statements.py``: gross profit = revenue + cogs, EBITDA = gross profit +
personnel + other opex, EBIT = EBITDA + depreciation, PBT = EBIT + interest, net profit = PBT + tax) and the metric
registry's definitions (``modules/budgeting_fpa/metrics.yaml``); ``metric_conflicts`` reports a registry definition
that differs instead of overriding it. Tolerance and materiality are the engine's (``statements.TOLERANCE``,
``budget.materiality``); no new threshold is invented.

A missing figure is ``None`` with a reason — never ``0`` (a zero is only a zero the rows hold).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import defaultdict
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Iterable

from modules.budgeting_fpa.engine import budget as B
from modules.budgeting_fpa.engine import statements as S

ENGINE_VERSION = "baseline-calc-1"
TOLERANCE = Decimal(
    str(S.TOLERANCE)
)  # 0.01 currency units per line (ADR-FPA-013) — the engine's, not a new one
CENT = Decimal("0.01")
PL_LINES = (
    S.PL_LINES
)  # revenue, cogs, personnel, other_opex, depreciation, interest, tax
EBITDA_LINES = ("revenue", "cogs", "personnel", "other_opex")
ASSETS = S.ASSET_LINES
LIABILITIES = S.LIABILITY_LINES
EQUITY = S.EQUITY_LINES
BS_LINES = S.BS_LINES
_PERIOD = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)

# key, label, direction (how a positive change reads), unit, how it is derived from the lines (for the inspector)
KPIS: tuple[tuple[str, str, str, str, str], ...] = (
    ("revenue", "Revenue", "higher_is_better", "currency", "sum of revenue postings"),
    (
        "cogs",
        "Cost of sales",
        "higher_is_better",
        "currency",
        "sum of cost-of-sales postings (negative: a cost)",
    ),
    (
        "gross_profit",
        "Gross profit",
        "higher_is_better",
        "currency",
        "revenue + cost of sales",
    ),
    (
        "personnel",
        "Personnel cost",
        "higher_is_better",
        "currency",
        "sum of personnel postings (negative)",
    ),
    (
        "other_opex",
        "Other operating cost",
        "higher_is_better",
        "currency",
        "sum of other opex postings (negative)",
    ),
    (
        "operating_costs",
        "Operating costs",
        "lower_is_better",
        "currency",
        "−(personnel + other opex), shown as a positive cost",
    ),
    (
        "ebitda",
        "EBITDA",
        "higher_is_better",
        "currency",
        "revenue + cost of sales + personnel + other opex",
    ),
    (
        "ebitda_margin_pct",
        "EBITDA margin",
        "higher_is_better",
        "percent",
        "100 × EBITDA ÷ revenue",
    ),
    (
        "depreciation",
        "Depreciation",
        "higher_is_better",
        "currency",
        "sum of depreciation postings (negative)",
    ),
    ("ebit", "EBIT", "higher_is_better", "currency", "EBITDA + depreciation"),
    (
        "interest",
        "Interest",
        "higher_is_better",
        "currency",
        "sum of interest postings",
    ),
    ("pbt", "Profit before tax", "higher_is_better", "currency", "EBIT + interest"),
    ("tax", "Tax", "higher_is_better", "currency", "sum of tax postings"),
    (
        "net_profit",
        "Net profit",
        "higher_is_better",
        "currency",
        "profit before tax + tax",
    ),
)
KPI_META = {
    k: {"label": lab, "direction": d, "unit": u, "formula": f}
    for k, lab, d, u, f in KPIS
}
HEADLINE = ("revenue", "ebitda", "operating_costs", "net_profit")
# registered metric ↔ the P&L lines this module sums for it (METRIC_DEFINITION_CONFLICT if the registry differs)
REGISTRY_LINES = {
    "revenue": ("revenue",),
    "gross_profit": ("revenue", "cogs"),
    "ebitda": EBITDA_LINES,
    "ebit": EBITDA_LINES + ("depreciation",),
    "net_profit": PL_LINES,
    "cash": ("cash",),
}


class CalcError(ValueError):
    """An input the arithmetic cannot use (a non-finite amount, a malformed period)."""


# ----------------------------------------------------------------------------------------------- numbers


def dec(v: Any) -> Decimal:
    """A finite Decimal from a row value (float, str, Decimal); NaN/Infinity is an error, never a number (DQ-B13)."""
    if isinstance(v, Decimal):
        d = v
    else:
        if isinstance(v, float) and not math.isfinite(v):
            raise CalcError(f"non-finite amount {v!r}")
        try:
            d = Decimal(str(v))
        except (InvalidOperation, ValueError) as exc:
            raise CalcError(f"not an amount: {v!r}") from exc
    if not d.is_finite():
        raise CalcError(f"non-finite amount {v!r}")
    return d


def split_finite(
    rows: Iterable[dict[str, Any]], key: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(rows whose ``key`` is a finite amount, rows whose is not): the bad ones fail DQ-B13 and never enter a sum."""
    good, bad = [], []
    for r in rows:
        try:
            dec(r[key])
            good.append(r)
        except (CalcError, KeyError, TypeError):
            bad.append(r)
    return good, bad


def money(v: Decimal | None) -> Decimal | None:
    return None if v is None else v.quantize(CENT, rounding=ROUND_HALF_UP)


def num(v: Decimal | None) -> float | None:
    """The JSON form of a figure (money to the cent); the hash is taken over :func:`canon`, not over this."""
    return None if v is None else float(money(v))


def canon(v: Any) -> Any:
    """Canonical form for hashing: Decimals and floats as fixed-point strings, keys sorted (byte-stable, BL-086)."""
    if isinstance(v, Decimal):
        return format(v.normalize(), "f")
    if isinstance(v, float):
        return format(Decimal(str(v)).normalize(), "f")
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if isinstance(v, dict):
        return {
            str(k): canon(x) for k, x in sorted(v.items(), key=lambda kv: str(kv[0]))
        }
    if isinstance(v, (list, tuple)):
        return [canon(x) for x in v]
    return v


def chash(v: Any) -> str:
    return (
        "sha256:"
        + hashlib.sha256(
            json.dumps(canon(v), sort_keys=True, default=str).encode()
        ).hexdigest()
    )


def rows_hash(rows: Iterable[dict[str, Any]], key: list[str]) -> str:
    """sha256 over rows in grain order, values canonical (the Step 01 checker's normalisation,
    ``scripts/step01/check.py::content_hash``; parity is a test, so the two cannot drift)."""

    def norm(v: Any) -> Any:
        if isinstance(v, Decimal):
            return format(v.normalize(), "f")
        if isinstance(v, (date, datetime)):
            return v.isoformat()
        return v

    ordered = sorted(
        rows,
        key=lambda r: tuple("" if r.get(k) is None else str(r.get(k)) for k in key),
    )
    h = hashlib.sha256()
    for r in ordered:
        h.update(
            json.dumps(
                {k: norm(r[k]) for k in sorted(r)}, sort_keys=True, default=str
            ).encode()
        )
        h.update(b"\n")
    return "sha256:" + h.hexdigest()


def pct_change(
    cur: Decimal | None, ref: Decimal | None
) -> tuple[float | None, str | None]:
    """100 × (current − reference) ÷ |reference|; a zero or missing reference gives no percentage (never ∞ or 100 %)."""
    if cur is None or ref is None:
        return None, "NOT_COMPARABLE"
    if ref == 0:
        return None, "DENOMINATOR_ZERO"
    return float(
        ((cur - ref) * 100 / abs(ref)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    ), None


def compare(
    cur: Decimal | None, ref: Decimal | None, direction: str
) -> dict[str, Any] | None:
    """A comparison in the canonical sign; favourable by the metric's direction, never by the display sign."""
    if cur is None or ref is None:
        return None
    delta = cur - ref
    pct, why = pct_change(cur, ref)
    fav = None if delta == 0 else (delta > 0) == (direction == "higher_is_better")
    return {
        "reference": num(ref),
        "delta": num(delta),
        "pct": pct,
        "pct_status": why,
        "favourable": fav,
    }


# ----------------------------------------------------------------------------------------------- periods


def is_period(p: Any) -> bool:
    return isinstance(p, str) and bool(_PERIOD.match(p))


def month_label(p: str) -> str:
    try:
        return f"{_MONTHS[int(p[5:7]) - 1]} {p[:4]}"
    except (ValueError, IndexError, TypeError):
        return str(p)


def range_label(ps: list[str]) -> str:
    if not ps:
        return "—"
    return (
        month_label(ps[0])
        if len(ps) == 1
        else f"{month_label(ps[0])} – {month_label(ps[-1])}"
    )


def _shift_month(p: str, n: int) -> str:
    y, m = int(p[:4]), int(p[5:7]) - 1 + n
    return f"{y + m // 12}-{m % 12 + 1:02d}"


def fiscal_periods(
    calendar: list[dict[str, Any]],
    cutoff: str,
    start_month: int = 1,
    target_fiscal_year: int | None = None,
) -> dict[str, Any]:
    """The period sets of §3.3 from the fiscal calendar rows (``period``, ``fiscal_year``, ``status``).

    Current YTD = the cutoff's fiscal year up to the cutoff; prior comparable YTD = the same fiscal months one year
    earlier; prior FY = all months of the previous fiscal year (complete only if all are closed); the open months of
    the current fiscal year are listed as missing outlook months; the target horizon is the target fiscal year's
    twelve months (never "the next twelve months after the cutoff"). Duplicates, gaps and a cutoff that is not a
    closed month are errors, not adjustments."""
    errors: list[str] = []
    seen: dict[str, int] = {}
    for r in calendar:
        seen[r["period"]] = seen.get(r["period"], 0) + 1
    dups = sorted(p for p, n in seen.items() if n > 1)
    if dups:
        errors.append(f"duplicate fiscal periods: {', '.join(dups)}")
    by = {r["period"]: r for r in calendar}
    if cutoff not in by:
        return {
            "errors": errors + [f"the cutoff {cutoff} is not in the fiscal calendar"]
        }
    if by[cutoff].get("status") != "closed":
        errors.append(f"the cutoff {cutoff} is {by[cutoff].get('status')}, not closed")
    fy = int(by[cutoff]["fiscal_year"])

    def months_of(year: int) -> list[str]:
        return sorted(p for p, r in by.items() if int(r["fiscal_year"]) == year)

    cur_fy = months_of(fy)
    prior_fy = months_of(fy - 1)
    for name, ms in (("current", cur_fy), ("prior", prior_fy)):
        for a, b in zip(ms, ms[1:]):
            if _shift_month(a, 1) != b:
                errors.append(
                    f"the {name} fiscal year is not contiguous between {a} and {b}"
                )
    ytd = [p for p in cur_fy if p <= cutoff]
    # the calendar rows carry the fiscal-year mapping; the company row's start month must agree with them
    if cur_fy and int(cur_fy[0][5:7]) != start_month and len(cur_fy) == 12:
        errors.append(
            f"fiscal year {fy} starts in {cur_fy[0]}, not in month {start_month} as the company row says"
        )
    prior_ytd = [_shift_month(p, -12) for p in ytd]
    missing_prior = [p for p in prior_ytd if p not in by]
    open_ytd = [p for p in ytd if by[p].get("status") != "closed"]
    if open_ytd:
        errors.append(f"months inside the YTD are not closed: {', '.join(open_ytd)}")
    tfy = target_fiscal_year or fy + 1
    tgt = months_of(tfy)
    if (
        len(tgt) != 12 and len(cur_fy) == 12
    ):  # not in the calendar yet: the current year's months, shifted
        tgt = [_shift_month(p, 12 * (tfy - fy)) for p in cur_fy]
    prior_closed = [p for p in prior_fy if by[p].get("status") == "closed"]
    return {
        "errors": errors,
        "fiscal_year": fy,
        "cutoff": cutoff,
        "current_ytd": ytd,
        "prior_ytd": prior_ytd,
        "prior_ytd_missing": missing_prior,
        "prior_fy": prior_fy,
        "prior_fy_complete": len(prior_fy) == 12 and len(prior_closed) == 12,
        "fy_months": cur_fy,
        "missing_outlook": [p for p in cur_fy if p > cutoff],
        "open_or_future": {p: by[p].get("status") for p in cur_fy if p > cutoff},
        "target_fiscal_year": tfy,
        "target_horizon": tgt,
        "labels": {
            "current_ytd": f"FY{fy} YTD · {range_label(ytd)}",
            "prior_ytd": f"FY{fy - 1} same months · {range_label(prior_ytd)}",
            "prior_fy": f"FY{fy - 1} full year · {range_label(prior_fy)}",
            "target_horizon": f"FY{tfy} · {range_label(tgt)}",
        },
    }


# ----------------------------------------------------------------------------------------------- P&L


def pl_lines(
    rows: Iterable[dict[str, Any]],
    periods: Iterable[str],
    entities: set[str] | None = None,
    bus: set[str] | None = None,
) -> dict[str, Decimal]:
    """Line totals over a period set and a scope (profit-effect sign). Lines with no rows are absent, not zero."""
    ps = set(periods)
    out: dict[str, Decimal] = {}
    for r in rows:
        if r["period"] not in ps or (
            entities is not None and r["entity_id"] not in entities
        ):
            continue
        if bus is not None and r.get("bu_id") not in bus:
            continue
        out[r["line"]] = out.get(r["line"], Decimal(0)) + dec(r["amount"])
    return out


def kpis(lines: dict[str, Decimal]) -> dict[str, Decimal | None]:
    """The engine's subtotals from line totals; a subtotal needs every line it sums (else None)."""

    def s(*ls: str) -> Decimal | None:
        if not all(x in lines for x in ls):
            return None
        return sum((lines[x] for x in ls), Decimal(0))

    out: dict[str, Decimal | None] = {ln: lines.get(ln) for ln in PL_LINES}
    out["gross_profit"] = s("revenue", "cogs")
    out["ebitda"] = s(*EBITDA_LINES)
    out["ebit"] = s(*EBITDA_LINES, "depreciation")
    out["pbt"] = s(*EBITDA_LINES, "depreciation", "interest")
    out["net_profit"] = s(*PL_LINES)
    opex = s("personnel", "other_opex")
    out["operating_costs"] = None if opex is None else -opex
    rev, e = out["revenue"], out["ebitda"]
    out["ebitda_margin_pct"] = (
        None if rev in (None, Decimal(0)) or e is None else e * 100 / rev
    )
    return out


def monthly(
    rows: Iterable[dict[str, Any]],
    periods: list[str],
    entities: set[str] | None,
    key: str,
) -> list[Decimal | None]:
    """One KPI per month (None for a month without rows)."""
    rows = list(rows)
    out: list[Decimal | None] = []
    for p in periods:
        ls = pl_lines(rows, [p], entities)
        out.append(kpis(ls).get(key) if ls else None)
    return out


def ebitda_bridge(
    actual: dict[str, Decimal], budget: dict[str, Decimal]
) -> dict[str, Any]:
    """Budget EBITDA + Δrevenue + Δcogs + Δpersonnel + Δother opex = actual EBITDA (§5.6 A), with its tie-out."""
    a = kpis(actual)["ebitda"]
    b = kpis(budget)["ebitda"]
    if a is None or b is None:
        return {
            "status": "UNAVAILABLE",
            "reason": "EBITDA needs all four lines in both the actuals and the budget.",
        }
    steps = [{"step": "Budget EBITDA", "line": None, "value": num(b), "kind": "start"}]
    total = b
    for ln in EBITDA_LINES:
        d = actual.get(ln, Decimal(0)) - budget.get(ln, Decimal(0))
        total += d
        steps.append(
            {
                "step": KPI_META[ln]["label"],
                "line": ln,
                "value": num(d),
                "kind": "delta",
            }
        )
    steps.append(
        {"step": "Actual EBITDA", "line": None, "value": num(a), "kind": "end"}
    )
    residual = total - a
    return {
        "status": "TIED" if abs(residual) <= TOLERANCE else "NOT_TIED",
        "steps": steps,
        "residual": num(residual),
        "tolerance": num(TOLERANCE),
        "method": "Ledger-line bridge: each step is actual − budget in the profit-effect sign (positive is "
        "favourable).",
    }


# ----------------------------------------------------------------------------------------------- balance sheet


def bs_residuals(
    rows: Iterable[dict[str, Any]], periods: Iterable[str], entities: Iterable[str]
) -> list[dict[str, Any]]:
    """Assets − (liabilities + equity) per entity and month — never netted across entities (§5.3, BL-031)."""
    ps, es = set(periods), set(entities)
    acc: dict[tuple[str, str], list[Decimal]] = defaultdict(
        lambda: [Decimal(0), Decimal(0), Decimal(0)]
    )
    seen: set[tuple[str, str]] = set()
    for r in rows:
        if r["period"] not in ps or r["entity_id"] not in es:
            continue
        k = (r["entity_id"], r["period"])
        seen.add(k)
        i = 0 if r["line"] in ASSETS else (1 if r["line"] in LIABILITIES else 2)
        acc[k][i] += dec(r["balance"])
    out = []
    for e in sorted(es):
        for p in sorted(ps):
            if (e, p) not in seen:
                out.append({"entity_id": e, "period": p, "status": "MISSING"})
                continue
            a, li, eq = acc[(e, p)]
            res = a - (li + eq)
            out.append(
                {
                    "entity_id": e,
                    "period": p,
                    "assets": num(a),
                    "liabilities": num(li),
                    "equity": num(eq),
                    "residual": num(res),
                    "status": "BALANCED" if abs(res) <= TOLERANCE else "UNBALANCED",
                }
            )
    return out


def bs_positions(
    rows: Iterable[dict[str, Any]], period: str, entities: set[str]
) -> dict[str, Decimal]:
    out: dict[str, Decimal] = {}
    for r in rows:
        if r["period"] == period and r["entity_id"] in entities:
            out[r["line"]] = out.get(r["line"], Decimal(0)) + dec(r["balance"])
    return out


# ----------------------------------------------------------------------------------------------- drivers


def price_volume(
    gl_cur: Decimal | None,
    gl_ref: Decimal | None,
    drivers: list[dict[str, Any]],
    cur_periods: list[str],
    ref_periods: list[str],
    entity_id: str,
) -> dict[str, Any]:
    """Volume and price effect for one entity's one-product revenue relation R = P × V (§5.6 B), against a
    reference period set, with the residual disclosed. Needs volume and price in every month of both sets, one unit
    each; otherwise UNAVAILABLE with the reason (never an invented split)."""
    vol = {
        r["period"]: r
        for r in drivers
        if r["entity_id"] == entity_id and r["driver_code"] == "volume"
    }
    prc = {
        r["period"]: r
        for r in drivers
        if r["entity_id"] == entity_id and r["driver_code"] == "price"
    }
    need = cur_periods + ref_periods
    gaps = [p for p in need if p not in vol or p not in prc]
    if gaps:
        return {
            "status": "UNAVAILABLE",
            "reason": f"volume or price missing for {', '.join(gaps[:4])}",
        }
    units = {vol[p]["unit"] for p in need}, {prc[p]["unit"] for p in need}
    if len(units[0]) != 1 or len(units[1]) != 1:
        return {
            "status": "UNAVAILABLE",
            "reason": "the volume or price unit changes within the periods",
        }
    if gl_cur is None or gl_ref is None:
        return {
            "status": "UNAVAILABLE",
            "reason": "no ledger revenue for one of the period sets",
        }

    def agg(ps: list[str]) -> tuple[Decimal, Decimal]:
        v = sum((dec(vol[p]["value"]) for p in ps), Decimal(0))
        r = sum((dec(vol[p]["value"]) * dec(prc[p]["value"]) for p in ps), Decimal(0))
        return v, (r / v if v else Decimal(0))

    v1, p1 = agg(cur_periods)
    v0, p0 = agg(ref_periods)
    if v0 == 0 or v1 == 0:
        return {"status": "UNAVAILABLE", "reason": "a zero volume: no price per unit"}
    ve = (v1 - v0) * p0
    pe = v1 * (p1 - p0)
    dr = gl_cur - gl_ref
    return {
        "status": "AVAILABLE",
        "entity_id": entity_id,
        "volume_unit": next(iter(units[0])),
        "price_unit": next(iter(units[1])),
        "volume": {"current": num(v1), "reference": num(v0)},
        "price": {
            "current": float(p1.quantize(Decimal("0.0001"))),
            "reference": float(p0.quantize(Decimal("0.0001"))),
        },
        "revenue_change": num(dr),
        "volume_effect": num(ve),
        "price_effect": num(pe),
        "residual": num(dr - ve - pe),
        "method": "Volume effect = (V − V₀) × P₀; price effect = V × (P − P₀); residual = ledger revenue change − "
        "both (disclosed, not hidden). P is the volume-weighted price of the period set.",
    }


def driver_changes(
    drivers: list[dict[str, Any]], cur: list[str], ref: list[str], entities: set[str]
) -> list[dict[str, Any]]:
    """Per entity and driver: the YTD sum (flows) or average (rates/prices) against the same months a year earlier,
    with the unit. Descriptive only: a driver that moves is not a cause (§5.8)."""
    out = []
    keys = sorted(
        {
            (r["entity_id"], r["driver_code"], r["unit"])
            for r in drivers
            if r["entity_id"] in entities
        }
    )
    for e, code, unit in keys:
        rs = {
            r["period"]: dec(r["value"])
            for r in drivers
            if r["entity_id"] == e and r["driver_code"] == code and r["unit"] == unit
        }
        if not all(p in rs for p in cur + ref):
            out.append(
                {"entity_id": e, "driver": code, "unit": unit, "status": "INCOMPLETE"}
            )
            continue
        flow = unit.endswith("/month")
        agg = (
            (lambda ps: sum((rs[p] for p in ps), Decimal(0)))
            if flow
            else (lambda ps: sum((rs[p] for p in ps), Decimal(0)) / len(ps))
        )
        a, b = agg(cur), agg(ref)
        pct, why = pct_change(a, b)
        out.append(
            {
                "entity_id": e,
                "driver": code,
                "unit": unit,
                "basis": "sum" if flow else "average",
                "current": float(a.quantize(Decimal("0.0001"))),
                "reference": float(b.quantize(Decimal("0.0001"))),
                "pct": pct,
                "pct_status": why,
                "status": "AVAILABLE",
            }
        )
    return out


# ----------------------------------------------------------------------------------------------- materiality


def material(
    variance: Decimal, reference: Decimal, pct: float, abs_: float
) -> tuple[bool, str]:
    """The engine's materiality test (both thresholds, the organisation's settings) — not a new rule."""
    return B.materiality(variance, reference, pct, abs_)


def robust_outliers(
    series: list[tuple[str, Decimal]], z: Decimal = Decimal("3.5")
) -> list[dict[str, Any]]:
    """Months whose value lies more than ``z`` robust deviations (median absolute deviation) from the median of the
    series — a stated, reproducible method with its data-size caveat, not a model's opinion."""
    if len(series) < 12:
        return []
    vals = sorted(v for _, v in series)
    n = len(vals)
    med = (vals[n // 2] + vals[(n - 1) // 2]) / 2
    dev = sorted(abs(v - med) for _, v in series)
    mad = (dev[n // 2] + dev[(n - 1) // 2]) / 2
    if mad == 0:
        return []
    out = []
    for p, v in series:
        score = Decimal("0.6745") * (v - med) / mad
        if abs(score) > z:
            out.append(
                {
                    "period": p,
                    "value": num(v),
                    "median": num(med),
                    "score": float(score.quantize(Decimal("0.01"))),
                }
            )
    return out


def metric_conflicts(defs: dict[str, dict[str, Any]]) -> dict[str, str]:
    """Registered definitions that sum other lines than this module does: METRIC_DEFINITION_CONFLICT per metric
    (the KPI is blocked, the registry is never overridden). ``defs``: metric id → {where, expression}."""
    out: dict[str, str] = {}
    for mid, want in REGISTRY_LINES.items():
        d = defs.get(mid)
        if not d:
            continue
        got = tuple(sorted(re.findall(r"'([a-z_]+)'", d.get("where") or "")))
        if got and got != tuple(sorted(want)):
            out[mid] = (
                f"registry sums {', '.join(got)}; the baseline sums {', '.join(sorted(want))}"
            )
    return out
