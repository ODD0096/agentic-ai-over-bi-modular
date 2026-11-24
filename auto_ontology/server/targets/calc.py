"""Target Processing arithmetic (Step 06 §6): pure ``Decimal`` functions, no database, no model.

* amounts: exact currency units with two decimals (``numeric(18,2)``); a figure the person did not give is ``None``
  (MISSING), never zero (TP-H11); a zero must be attested (a reason);
* the fiscal calendar: the reported target months are exactly Jan–Dec of the fiscal year; the months between the
  actuals cutoff and the fiscal year (Nov–Dec 2026 for Qarnet) are the bridge — listed, never filled (TP-H04);
* comparisons: an absolute difference against each valid basis; a growth percentage only where the metric allows it
  and the base is a positive full year. FY2026 YTD (Jan–Oct) is shown, but never as annual growth (§4.2, TP-008);
* allocation: the existing budget engine's largest-remainder spread (``engine.budget.spread``) over the eligible
  business units in a stable key order, so children tie to the group to the cent with no plug (§6.3, TP-019/020/027);
  stocks and ratios are refused (TP-024); signed EBITDA by explicit amounts (TP-025);
* controls TP-H01…H13 and the advisory checks of §9 over a revision's content and its context.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from auto_ontology.server.baseline import calc as bcalc
from modules.budgeting_fpa.engine import budget as engine_budget

from . import definitions as defs

CENT = Decimal("0.01")
ENGINE = "targets-calc-1"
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
MIN_REASON = 10
METHODS = ("PRIOR_YTD_SHARE", "EQUAL", "MANUAL_WEIGHTS", "MANUAL_AMOUNTS")
METHOD_LABELS = {
    "PRIOR_YTD_SHARE": "Share of the closed year-to-date actuals",
    "EQUAL": "Equal split (a management choice)",
    "MANUAL_WEIGHTS": "Weights chosen by the analyst",
    "MANUAL_AMOUNTS": "Amounts set per business unit",
}


class CalcError(ValueError):
    """A refused input: ``code`` is the API's ``detail.code`` (422)."""

    def __init__(self, code: str, message: str, **extra: Any) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.extra = extra


chash = bcalc.chash


def money(v: Any, what: str = "amount") -> Decimal | None:
    """A money amount from a decimal string or number: two decimals at most, finite; ``None`` stays ``None``."""
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        raise CalcError("INVALID_AMOUNT", f"{what} must be a number.")
    try:
        d = Decimal(str(v).strip().replace(",", ""))
    except (InvalidOperation, ValueError) as exc:
        raise CalcError("INVALID_AMOUNT", f"{what} is not a number.") from exc
    if not d.is_finite():
        raise CalcError("INVALID_AMOUNT", f"{what} must be finite.")
    if d != d.quantize(CENT):
        raise CalcError(
            "INVALID_AMOUNT",
            f"{what} has more than two decimals (currency units to the cent).",
        )
    if abs(d) >= Decimal("1e16"):
        raise CalcError("INVALID_AMOUNT", f"{what} is out of range.")
    return d.quantize(CENT)


def s(v: Decimal | None) -> str | None:
    """The stored/JSON form of an amount (a decimal string, so the hash and the API never round through float)."""
    return None if v is None else format(v.quantize(CENT), "f")


def dec(v: Any) -> Decimal | None:
    return None if v is None else Decimal(str(v))


def month_label(p: str) -> str:
    try:
        return f"{_MONTHS[int(p[5:7]) - 1]} {p[:4]}"
    except (ValueError, IndexError, TypeError):
        return str(p)


# ----------------------------------------------------------------------------------------------- the calendar


def _next(p: str) -> str:
    y, m = int(p[:4]), int(p[5:7])
    return f"{y + 1}-01" if m == 12 else f"{y}-{m + 1:02d}"


def calendar(fiscal_year: int, cutoff: str) -> dict[str, Any]:
    """The target calendar: 12 reported months Jan–Dec FY; the calculation window from the month after the cutoff to
    Dec FY; the bridge months between them (not filled here: they have no released outlook)."""
    reported = [f"{fiscal_year}-{m:02d}" for m in range(1, 13)]
    calc_periods: list[str] = []
    p = _next(cutoff)
    while p <= reported[-1]:
        calc_periods.append(p)
        p = _next(p)
    bridge = [x for x in calc_periods if x < reported[0]]
    return {
        "fiscal_year": fiscal_year,
        "actuals_cutoff": cutoff,
        "reported_target_periods": reported,
        "calculated_periods": calc_periods,
        "bridge_periods": bridge,
        "period_key": f"FY{fiscal_year}",
        "label": f"Jan {fiscal_year} – Dec {fiscal_year}",
    }


def calendar_problems(cal: dict[str, Any]) -> list[str]:
    """TP-004/005: exactly Jan–Dec of the fiscal year, each once; a rolling Nov–Oct window is not a fiscal year."""
    fy = cal.get("fiscal_year")
    want = [f"{fy}-{m:02d}" for m in range(1, 13)]
    got = list(cal.get("reported_target_periods") or [])
    out = []
    if got != want:
        missing = [p for p in want if p not in got]
        extra = [p for p in got if p not in want]
        out.append(
            "The target months are not exactly Jan–Dec "
            f"{fy}: missing {', '.join(missing) or '—'}; outside the year {', '.join(extra) or '—'}."
        )
    if len(set(got)) != len(got):
        out.append("A target month appears twice.")
    if cal.get("actuals_cutoff") and str(cal["actuals_cutoff"]) >= want[0]:
        out.append(
            f"FY{fy} has closed months (cutoff {cal['actuals_cutoff']}): it cannot be a target year."
        )
    return out


# ----------------------------------------------------------------------------------------------- comparisons


def growth_pct(
    target: Decimal | None, base: Decimal | None, metric_id: str
) -> float | None:
    """100 × (target / base − 1), only when the metric allows multiplicative growth and the base is positive (§6.1:
    a negative or zero base has no percentage — an absolute difference only)."""
    m = defs.CATALOG[metric_id]
    if target is None or base is None or not m["growth_allowed"] or base <= 0:
        return None
    return float(
        ((target / base - 1) * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    )


def favourable(delta: Decimal | None, metric_id: str) -> bool | None:
    if delta is None or delta == 0:
        return None
    d = defs.CATALOG[metric_id]["direction"]
    if d == "higher_is_better":
        return delta > 0
    if d == "lower_is_better":
        return delta < 0
    return None


def comparisons(
    metric_id: str, target: Decimal | None, refs: dict[str, Any]
) -> list[dict[str, Any]]:
    """One row per comparison basis (§6.2), each labelled with what it is. ``refs`` holds the reference values in the
    metric's presentation sign (OPEX positive), prepared by the service from the pinned baseline and approved
    plans."""
    rows: list[dict[str, Any]] = []
    fy = refs.get("fiscal_year")

    def add(
        basis: str,
        label: str,
        value: Decimal | None,
        *,
        comparable: bool,
        status: str | None = None,
        note: str | None = None,
    ) -> None:
        delta = (
            (target - value)
            if (target is not None and value is not None and comparable)
            else None
        )
        rows.append(
            {
                "basis": basis,
                "label": label,
                "value": s(value),
                "status": status
                or ("AVAILABLE" if value is not None else "DATA_MISSING"),
                "delta": s(delta),
                "growth_pct": growth_pct(target, value, metric_id)
                if comparable
                else None,
                "favourable": favourable(delta, metric_id),
                "comparable_as_annual": comparable,
                "note": note,
            }
        )

    agg = defs.CATALOG[metric_id]["aggregation"]
    if agg == "SUM_FLOW":
        if metric_id == "CAPEX_FY":
            add(
                "FY_PRIOR_CAPEX",
                f"FY{fy - 1} capital expenditure",
                None,
                comparable=False,
                status="DATA_MISSING",
                note="Historical CAPEX paid is not certifiable from the ledger (Step 05): no comparison is formed.",
            )
        else:
            add(
                "PRIOR_APPROVED_BUDGET",
                f"FY{fy - 1} approved budget (full year)",
                refs.get("budget_fy"),
                comparable=True,
                note=refs.get("budget_note"),
            )
            add(
                "PRIOR_FY_ACTUAL",
                f"FY{fy - 2} actual (full year)",
                refs.get("prior_fy"),
                comparable=True,
                note=refs.get("prior_fy_note"),
            )
            add(
                "CURRENT_YTD_ACTUAL",
                f"FY{fy - 1} YTD actual ({refs.get('ytd_window') or 'closed months'})",
                refs.get("ytd"),
                comparable=False,
                note="Year to date only: shown for context, never as annual growth.",
            )
            add(
                "CURRENT_FULL_YEAR",
                f"FY{fy - 1} full year",
                None,
                comparable=False,
                status="DATA_MISSING",
                note="No released outlook for "
                + (
                    ", ".join(month_label(p) for p in refs.get("missing_periods") or [])
                    or "the open months"
                )
                + ": no FY figure is formed.",
            )
        if refs.get("legacy_draft") is not None:
            add(
                "LEGACY_DRAFT_TARGETS",
                f"Earlier FY{fy} draft targets (reference only)",
                refs.get("legacy_draft"),
                comparable=False,
                status="REFERENCE",
                note="The legacy draft's business-unit targets, read as a reference; never approved.",
            )
    elif agg == "LAST_STOCK":
        add(
            "POSITION_AT_CUTOFF",
            f"Cash at {refs.get('cutoff_label') or 'the cutoff'} (latest closed)",
            refs.get("cash_cutoff"),
            comparable=True,
            note="A closing position: compared as a difference, never summed over months.",
        )
    return rows


def margin(ebitda: Decimal | None, revenue: Decimal | None) -> float | None:
    """EBITDA margin from the totals (§6.1, TP-015): never an average of unit margins; None without positive revenue."""
    if ebitda is None or revenue is None or revenue <= 0:
        return None
    return float(
        (ebitda / revenue * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    )


# ----------------------------------------------------------------------------------------------- allocation


def _reason(v: Any, what: str) -> str:
    r = str(v or "").strip()
    if len(r) < MIN_REASON:
        raise CalcError(
            "MISSING_INPUT",
            f"Give a reason for {what} (at least {MIN_REASON} characters).",
        )
    return r


def allocate(
    metric_id: str,
    group_value: Decimal | None,
    method: str,
    children: list[dict[str, Any]],
    *,
    weights: dict[str, Any] | None = None,
    amounts: dict[str, Any] | None = None,
    references: dict[str, Decimal | None] | None = None,
    exclusions: list[dict[str, Any]] | None = None,
    adjustment: dict[str, Any] | None = None,
    rationale: str | None = None,
) -> dict[str, Any]:
    """Allocate a group target to the eligible business units (``children``: server-derived ``{bu_id, entity_id,
    name}``). Returns the children's amounts, which tie to the group (with an explicit, reasoned adjustment if any) to
    the cent. Refuses what would mislead instead of guessing."""
    m = defs.CATALOG.get(metric_id)
    if not m:
        raise CalcError("UNKNOWN_METRIC", f"Unknown target metric {metric_id}.")
    if m["aggregation"] != "SUM_FLOW":
        raise CalcError(
            "NON_ADDITIVE_ALLOCATION",
            f"{m['label']} is a {m['basis'].replace('_', ' ')}: it is not split over business units "
            "(a closing position or a ratio follows from the totals).",
        )
    if method not in METHODS:
        raise CalcError(
            "INVALID_METHOD", f"The allocation methods are {', '.join(METHODS)}."
        )
    if group_value is None:
        raise CalcError(
            "MISSING_INPUT",
            f"Set the group {m['label'].lower()} target before allocating it.",
        )
    by_bu = {c["bu_id"]: c for c in children}
    if not by_bu:
        raise CalcError("MISSING_INPUT", "No business unit is in the package's scope.")
    excl: dict[str, str] = {}
    for x in exclusions or []:
        b = str(x.get("bu_id") or "")
        if b not in by_bu:
            raise CalcError(
                "UNKNOWN_SCOPE",
                f"{b or 'A business unit'} is not in the package's scope.",
            )
        excl[b] = _reason(x.get("reason"), f"excluding {by_bu[b].get('name', b)}")
    eligible = sorted(
        b for b in by_bu if b not in excl
    )  # stable key order: the tie-break never depends on input order
    if not eligible:
        raise CalcError(
            "MISSING_INPUT", "Every business unit is excluded: nothing to allocate to."
        )
    for src in (weights or {}, amounts or {}):
        for b in src:
            if b not in by_bu:
                raise CalcError(
                    "UNKNOWN_SCOPE",
                    f"{b} is not a business unit of the package's scope.",
                )
            if b in excl:
                raise CalcError(
                    "INVALID_INPUT",
                    f"{by_bu[b].get('name', b)} is excluded and gets no share.",
                )
    adj = Decimal(0)
    adj_out = None
    if adjustment and (adjustment.get("amount") not in (None, "", "0", "0.00", 0)):
        adj = money(adjustment.get("amount"), "the group adjustment") or Decimal(0)
        adj_out = {
            "amount": s(adj),
            "reason": _reason(adjustment.get("reason"), "the group adjustment"),
            "source": str(adjustment.get("source") or "").strip(),
        }
        if len(adj_out["source"]) < 3:
            raise CalcError(
                "MISSING_INPUT",
                "A group adjustment names its source (e.g. intercompany elimination).",
            )
    to_allocate = group_value - adj
    signed = bool(m.get("signed_children"))
    warnings: list[str] = []
    if method in ("EQUAL", "MANUAL_WEIGHTS", "MANUAL_AMOUNTS"):
        rationale = _reason(rationale, "this allocation method")
    if method == "MANUAL_AMOUNTS":
        vals: dict[str, Decimal] = {}
        for b in eligible:
            if b not in (amounts or {}):
                raise CalcError(
                    "MISSING_INPUT",
                    f"Give an amount for {by_bu[b].get('name', b)} (missing is not zero).",
                )
            v = money((amounts or {})[b], f"the amount for {by_bu[b].get('name', b)}")
            assert v is not None
            if v < 0 and not signed:
                raise CalcError(
                    "INVALID_AMOUNT", f"A {m['label'].lower()} target is not negative."
                )
            vals[b] = v
        total = sum(vals.values(), Decimal(0))
        if total != to_allocate:
            raise CalcError(
                "ALLOCATION_DOES_NOT_TIE",
                f"The business units add up to {s(total)}, the group target"
                + (" less the adjustment" if adj else "")
                + f" is {s(to_allocate)}: difference {s(to_allocate - total)}. No plug is added.",
                difference=s(to_allocate - total),
            )
        w = {b: (vals[b] / to_allocate if to_allocate else None) for b in eligible}
        result = vals
    else:
        if method == "EQUAL":
            wraw = {b: Decimal(1) for b in eligible}
            warnings.append(
                "An equal split is arbitrary: it is labelled as a management choice."
            )
        elif method == "MANUAL_WEIGHTS":
            wraw = {}
            for b in eligible:
                if b not in (weights or {}):
                    raise CalcError(
                        "MISSING_INPUT", f"Give a weight for {by_bu[b].get('name', b)}."
                    )
                try:
                    wv = Decimal(str((weights or {})[b]))
                except (InvalidOperation, ValueError) as exc:
                    raise CalcError(
                        "INVALID_WEIGHT", "A weight is a number between 0 and 1."
                    ) from exc
                if not wv.is_finite() or wv < 0 or wv > 1:
                    raise CalcError(
                        "INVALID_WEIGHT", "A weight is a number between 0 and 1."
                    )
                wraw[b] = wv
            if sum(wraw.values(), Decimal(0)) != 1:
                raise CalcError(
                    "INVALID_WEIGHT",
                    f"The weights add up to {sum(wraw.values(), Decimal(0))}, not 1.",
                )
            warnings.append("Manual weights: the Head of FP&A confirms them at G1.")
        else:  # PRIOR_YTD_SHARE
            refs = references or {}
            missing = [by_bu[b].get("name", b) for b in eligible if refs.get(b) is None]
            if missing:
                raise CalcError(
                    "MISSING_REFERENCE",
                    f"No closed actuals for {', '.join(missing)}: choose another method.",
                )
            vals_ref = {b: refs[b] for b in eligible}
            pos = [v for v in vals_ref.values() if v and v > 0]
            neg = [v for v in vals_ref.values() if v and v < 0]
            if pos and neg:
                raise CalcError(
                    "MIXED_SIGN_REFERENCE",
                    "The units' actuals have mixed signs (a unit makes a loss): a share would be misleading. Set the "
                    "amounts per business unit instead.",
                )
            if not pos and not neg:
                raise CalcError(
                    "MIXED_SIGN_REFERENCE",
                    "The units' actuals are all zero: no share can be formed.",
                )
            wraw = {b: abs(v) for b, v in vals_ref.items()}
        if any(v < 0 for v in wraw.values()) or not any(v > 0 for v in wraw.values()):
            raise CalcError(
                "INVALID_WEIGHT", "Weights must be non-negative and not all zero."
            )
        if to_allocate < 0 and not signed:
            raise CalcError(
                "INVALID_AMOUNT", f"A {m['label'].lower()} target is not negative."
            )
        try:
            sp = engine_budget.spread(
                to_allocate,
                eligible,
                method="weights",
                weights=[wraw[b] for b in eligible],
            )
        except engine_budget.BudgetEngineError as exc:
            raise CalcError("INVALID_INPUT", str(exc)) from exc
        result = {
            ln["period"]: Decimal(str(ln["amount"])).quantize(CENT)
            for ln in sp["lines"]
        }
        tw = sum(wraw.values(), Decimal(0))
        w = {b: wraw[b] / tw for b in eligible}
    total = sum(result.values(), Decimal(0))
    if (
        total + adj != group_value
    ):  # the engine's guarantee, re-proved in Decimal (never trusted through float)
        raise CalcError(
            "ALLOCATION_DOES_NOT_TIE",
            "The allocation does not tie to the group target.",
        )
    out_children = [
        {
            "bu_id": b,
            "entity_id": by_bu[b].get("entity_id"),
            "name": by_bu[b].get("name", b),
            "weight": None
            if w.get(b) is None
            else format(w[b].quantize(Decimal("0.000001")), "f"),
            "value": s(result[b]),
        }
        for b in eligible
    ]
    return {
        "metric_id": metric_id,
        "method": method,
        "method_label": METHOD_LABELS[method],
        "group_value": s(group_value),
        "children": out_children,
        "excluded": [
            {"bu_id": b, "name": by_bu[b].get("name", b), "reason": r}
            for b, r in sorted(excl.items())
        ],
        "group_adjustment": adj_out,
        "sum_children": s(total),
        "residual": s(group_value - total - adj),
        "rationale": rationale or None,
        "weights_in": {b: str(v) for b, v in sorted((weights or {}).items())}
        if method == "MANUAL_WEIGHTS"
        else None,
        "amounts_in": {b: s(money(v)) for b, v in sorted((amounts or {}).items())}
        if method == "MANUAL_AMOUNTS"
        else None,
        "engine": "modules/budgeting_fpa/engine/budget.spread (largest remainder)"
        if method != "MANUAL_AMOUNTS"
        else "explicit amounts (Decimal tie-out)",
        "warnings": warnings,
    }


# ----------------------------------------------------------------------------------------------- controls


def _c(
    cid: str, title: str, severity: str, ok: bool | None, detail: str
) -> dict[str, Any]:
    return {
        "id": cid,
        "title": title,
        "severity": severity,
        "outcome": "NOT_APPLICABLE" if ok is None else ("PASS" if ok else "FAIL"),
        "detail": detail,
    }


def group_value(content: dict[str, Any], metric_id: str) -> Decimal | None:
    t = next(
        (x for x in content.get("targets") or [] if x["metric_id"] == metric_id), None
    )
    return dec(t.get("value")) if t else None


def allocation_state(
    content: dict[str, Any], metric_id: str, eligible: set[str]
) -> tuple[bool, str]:
    """Does the stored allocation of ``metric_id`` tie to the CURRENT group target with every eligible unit present or
    excluded with a reason?"""
    a = (content.get("allocations") or {}).get(metric_id)
    g = group_value(content, metric_id)
    if g is None:
        return False, "no group target"
    if not a:
        return False, "not allocated to the business units"
    if a.get("group_value") != s(g):
        return (
            False,
            f"allocated for {a.get('group_value')}, the group target is now {s(g)}: allocate again",
        )
    kids = {c["bu_id"] for c in a.get("children") or []}
    excl = {x["bu_id"] for x in a.get("excluded") or []}
    if kids & excl or (kids | excl) != eligible:
        missing = sorted(eligible - kids - excl)
        return False, f"business units missing: {', '.join(missing) or '—'}"
    total = sum((Decimal(c["value"]) for c in a.get("children") or []), Decimal(0))
    adj = dec((a.get("group_adjustment") or {}).get("amount")) or Decimal(0)
    if total + adj != g:
        return False, f"children {s(total)} + adjustment {s(adj)} ≠ group {s(g)}"
    if len(kids) != len(a.get("children") or []):
        return False, "a business unit appears twice"
    return True, f"{len(kids)} business units tie to {s(g)} to the cent" + (
        f" with an adjustment of {s(adj)}" if adj else ""
    )


def controls(content: dict[str, Any], ctx: dict[str, Any]) -> list[dict[str, Any]]:
    """The hard controls (§9.1) and advisory checks (§9.2) of a revision. ``ctx``: the live context the service
    reads (baseline state now, cutoff, eligible units, currency, financial evaluation, reference validity)."""
    pol = content.get("policy") or {}
    cal = content.get("calendar") or {}
    out: list[dict[str, Any]] = []
    b_ok = bool(ctx.get("baseline_current"))
    out.append(
        _c(
            "TP-H01",
            "Baseline accepted for targets, current and the pinned version",
            "HARD",
            b_ok,
            ctx.get("baseline_detail")
            or ("Accepted and unchanged." if b_ok else "Not accepted or changed."),
        )
    )
    eligible: set[str] = set(ctx.get("eligible_bus") or [])
    scope = content.get("scope") or {}
    unknown = sorted(set(scope.get("bu_ids") or []) - eligible)
    out.append(
        _c(
            "TP-H02",
            "Scope: every unit inside the package's entities and the reader's authority",
            "HARD",
            not unknown and bool(eligible),
            "Scope matches the accepted baseline's entities."
            if not unknown and eligible
            else f"Units outside the scope: {', '.join(unknown) or 'none in scope'}.",
        )
    )
    out.append(
        _c(
            "TP-H03",
            "Actuals cutoff closed; no actual period rewritten",
            "HARD",
            bool(ctx.get("cutoff_closed")),
            ctx.get("cutoff_detail") or "",
        )
    )
    cal_p = calendar_problems(cal)
    out.append(
        _c(
            "TP-H04",
            f"Fiscal year Jan–Dec {cal.get('fiscal_year')}: twelve target months, bridge explicit",
            "HARD",
            not cal_p,
            "; ".join(cal_p)
            if cal_p
            else f"12 target months {cal.get('label')}; bridge "
            + (
                ", ".join(month_label(p) for p in cal.get("bridge_periods") or [])
                or "none"
            )
            + " listed, not filled.",
        )
    )
    bad_units = [
        t["metric_id"]
        for t in content.get("targets") or []
        if t["metric_id"] not in defs.CATALOG
        or t.get("unit") != defs.CATALOG[t["metric_id"]]["unit"]
        or (t.get("currency") and t["currency"] != ctx.get("currency"))
    ]
    out.append(
        _c(
            "TP-H05",
            "Registered metric definitions, units and currency",
            "HARD",
            not bad_units,
            "Every target uses its registered definition in "
            + str(ctx.get("currency"))
            + "."
            if not bad_units
            else f"Wrong definition, unit or currency: {', '.join(bad_units)}.",
        )
    )
    dup = []
    for a in (content.get("allocations") or {}).values():
        ids = [c["bu_id"] for c in a.get("children") or []]
        dup += [b for b in set(ids) if ids.count(b) > 1]
    out.append(
        _c(
            "TP-H06",
            "Each business unit assigned once; group = sum of legal entities (no eliminations)",
            "HARD",
            not dup,
            "No unit counted twice. The group is a management roll-up of its legal entities; no consolidation "
            "eliminations are certified."
            if not dup
            else f"Counted twice: {', '.join(sorted(dup))}.",
        )
    )
    mandatory = list(pol.get("mandatory_metrics") or defs.HEADLINE)
    missing = [
        defs.label(mid) for mid in mandatory if group_value(content, mid) is None
    ]
    out.append(
        _c(
            "TP-H07",
            "Mandatory target metrics complete",
            "HARD",
            not missing,
            "Revenue, EBITDA, closing cash and CAPEX are set."
            if not missing
            else f"Missing (not zero): {', '.join(missing)}.",
        )
    )
    alloc_req = [
        m
        for m in pol.get("allocation_required") or []
        if group_value(content, m) is not None
    ]
    problems = []
    for mid in alloc_req:
        ok, why = allocation_state(content, mid, eligible)
        if not ok:
            problems.append(f"{defs.label(mid)}: {why}")
    out.append(
        _c(
            "TP-H08",
            "Allocation ties to the group target to the cent; stocks and ratios not split",
            "HARD",
            not problems if alloc_req else None,
            "; ".join(problems)
            if problems
            else (
                "Every additive target ties to its business units to the cent; closing cash is a group position."
                if alloc_req
                else "No additive target set yet."
            ),
        )
    )
    stored, computed = ctx.get("stored_hash"), ctx.get("computed_hash")
    out.append(
        _c(
            "TP-H09",
            "Content hash equals the revision (exact candidate)",
            "HARD",
            stored is not None and stored == computed,
            f"{(stored or '')[:19]}…"
            if stored == computed
            else "The stored content does not match its hash.",
        )
    )
    fin = ctx.get("financial") or {}
    need = bool(pol.get("require_financial_validation"))
    out.append(
        _c(
            "TP-H10",
            "Financial feasibility (three statements) when policy requires it",
            "HARD" if need else "ADVISORY",
            (fin.get("status") == "FINANCIALLY_VERIFIED")
            if need
            else (fin.get("status") == "FINANCIALLY_VERIFIED"),
            fin.get("reason") or "Not evaluated.",
        )
    )
    zeros = [
        defs.label(t["metric_id"])
        for t in content.get("targets") or []
        if t.get("value") is not None
        and Decimal(t["value"]) == 0
        and not t.get("zero_attested")
    ]
    out.append(
        _c(
            "TP-H11",
            "No missing value read as zero",
            "HARD",
            not zeros,
            "Missing targets stay missing; no zero without a reason."
            if not zeros
            else f"Zero without a stated reason: {', '.join(zeros)}.",
        )
    )
    out.append(
        _c(
            "TP-H12",
            "Segregation of duties and the approver's authority (Work policy)",
            "HARD",
            None,
            "Enforced at the G1 decision: the preparer and submitter never approve; hard controls are never "
            "overridden.",
        )
    )
    ref_p = ctx.get("reference_problems") or []
    out.append(
        _c(
            "TP-H13",
            "Attached scenario and optimization evidence is current and for this fiscal year",
            "HARD",
            not ref_p
            if (content.get("scenario_refs") or content.get("optimization_refs"))
            else None,
            "; ".join(ref_p)
            if ref_p
            else (
                "Every attached run is current."
                if (content.get("scenario_refs") or content.get("optimization_refs"))
                else "No scenario or optimization attached (quick target planning)."
            ),
        )
    )
    # advisory (§9.2)
    bref = content.get("baseline_ref") or {}
    ytd = bref.get("use_class") == "YTD_ONLY"
    out.append(
        _c(
            "TP-A01",
            "FY baseline is year to date only (qualified)",
            "ADVISORY",
            not ytd,
            "The baseline covers closed months only; "
            + (
                ", ".join(
                    month_label(p) for p in bref.get("missing_outlook_periods") or []
                )
                or "the open months"
            )
            + " have no released outlook. Comparisons say which basis they use."
            if ytd
            else "A full-year baseline is accepted.",
        )
    )
    big = []
    for cmp_ in ctx.get("comparisons") or []:
        for r in cmp_.get("rows") or []:
            if (
                r["basis"] == "PRIOR_APPROVED_BUDGET"
                and r.get("growth_pct") is not None
                and abs(r["growth_pct"])
                > float(pol.get("materiality_growth_pct") or 25)
            ):
                big.append(f"{cmp_['label']} {r['growth_pct']:+.1f}%")
    out.append(
        _c(
            "TP-A02",
            "Ambition plausible against the prior approved budget",
            "ADVISORY",
            not big,
            "Within the policy band."
            if not big
            else "Outside the band: " + ", ".join(big) + ".",
        )
    )
    manual = [
        defs.label(k)
        for k, a in (content.get("allocations") or {}).items()
        if a.get("method") in ("MANUAL_WEIGHTS", "MANUAL_AMOUNTS", "EQUAL")
    ]
    out.append(
        _c(
            "TP-A03",
            "Manual or equal allocations confirmed by the Head of FP&A",
            "ADVISORY",
            not manual,
            "Rule-based allocations only."
            if not manual
            else "Confirm at G1: " + ", ".join(manual) + ".",
        )
    )
    unbound = [
        a
        for a in content.get("assumptions") or []
        if a.get("impact_status") != "ENGINE_LINKED"
    ]
    out.append(
        _c(
            "TP-A04",
            "Assumptions without a verified engine link are labelled",
            "ADVISORY",
            not unbound,
            "No assumption."
            if not content.get("assumptions") and not unbound
            else (
                f"{len(unbound)} assumption(s) have no causal model: recorded as management assumptions, no "
                "numeric impact claimed."
                if unbound
                else "Every assumption is engine-linked."
            ),
        )
    )
    return out


def summary(checks: list[dict[str, Any]]) -> dict[str, Any]:
    hard = [
        c
        for c in checks
        if c["severity"] == "HARD" and c["outcome"] != "NOT_APPLICABLE"
    ]
    failed = [c for c in hard if c["outcome"] == "FAIL"]
    adv = [c for c in checks if c["severity"] == "ADVISORY" and c["outcome"] == "FAIL"]
    return {
        "hard_total": len(hard),
        "hard_passed": len(hard) - len(failed),
        "hard_failures": [c["id"] for c in failed],
        "advisories": [c["id"] for c in adv],
        "next_issue": failed[0] if failed else None,
    }
