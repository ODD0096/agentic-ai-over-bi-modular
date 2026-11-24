"""Budget and budget control engine (DESIGN §5.4; spec D2.1, D3, D4, L3, L6, FIN-04).

Pure functions, standard library only, no I/O. Amounts are currency units with
2 decimals (ADR-FPA-013). Arithmetic is exact (``Decimal`` / ``Fraction``);
every amount and percentage is returned as a ``float`` rounded half-up to
2 decimals, so returned parts tie out exactly in cents
(``sum(Decimal(str(x)) for x in parts)``).

Signs. The budget-control functions (``net_transfers``, ``availability``,
``match_commitments``, ``transfer_effect``, ``top_exceptions``) take *spend* as
a positive amount: a budget, a PR, a PO, a goods receipt, an invoice, a booked
cost. The caller turns profit-signed GL actuals (expense negative, DESIGN §3)
into spend before calling. ``reconcile_targets`` and ``variance_bridge`` take
amounts as stored and report signed arithmetic; they do not judge favourable or
unfavourable. Cash impact is not budget and is not an input anywhere here.

Missing values are never read as zero: a ``None`` amount raises
``BudgetEngineError`` with code ``MISSING_INPUT``. An absent key in a mapping
means there is no row, which is zero. Ids are compared and returned as text.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from fractions import Fraction
from typing import Any, TypedDict

# --------------------------------------------------------------------------- errors

MISSING_INPUT = "MISSING_INPUT"
INVALID_INPUT = "INVALID_INPUT"
INVALID_AMOUNT = "INVALID_AMOUNT"
INSUFFICIENT_AVAILABLE = "INSUFFICIENT_AVAILABLE"
NOT_FOUND = "NOT_FOUND"
SAME_CODE = "SAME_CODE"


class BudgetEngineError(ValueError):
    """Bad input; ``code`` is ``MISSING_INPUT`` or ``INVALID_INPUT``."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


# --------------------------------------------------------------------------- result shapes


class SpreadLine(TypedDict):
    period: str
    weight: float
    amount: float


class SpreadResult(TypedDict):
    total: float  # the total rounded half-up to `decimals`; the lines sum to it exactly
    input_total: float
    method: str
    decimals: int
    lines: list[SpreadLine]


class TargetRow(TypedDict):
    bu_id: str
    line: str
    target: float | None
    bottom_up: float | None
    gap: float | None
    gap_pct: float | None
    status: str  # on_target | below | above | no_target | no_submission
    period_count: int


class AvailabilityRow(TypedDict):
    budget_code: str
    approved: float
    approved_transfers: float
    budget: float  # approved + approved_transfers
    booked_actuals: float
    open_po: float
    open_pr: float
    open_pr_reserved: float  # open_pr when the policy reserves, else 0
    open_commitments: float  # open_po + open_pr_reserved
    consumed: float  # booked_actuals + open_commitments
    available: float
    utilisation_pct: float | None
    status: str  # overspent | near_exhausted | underused | ok


class CommitmentException(TypedDict):
    kind: str
    message: str
    amount: float | None
    budget_code: str | None
    po_id: str | None
    po_line_no: str | None
    invoice_id: str | None
    gr_id: str | None


class POLineResult(TypedDict):
    po_id: str
    po_line_no: str
    budget_code: str
    supplier_name: str | None
    source_status: str
    po_amount: float
    received: float
    invoiced: float
    open_commitment: float
    released: float  # remainder released by closing the PO
    status: str
    flags: list[str]  # allowed but notable: no_pr, pr_not_found, pr_cancelled
    exceptions: list[str]
    lineage: dict[str, Any]  # {pr: {...} | None, gr: [...], invoices: [...]}


class VarianceBridge(TypedDict):
    actual: float
    budget: float
    total_variance: float
    basis: str
    decomposed: bool
    components: dict[str, float | None] | None
    explained_actual: float | None
    explained_budget: float | None
    by_key: list[dict[str, Any]]
    excluded_keys: list[str]
    formulas: dict[str, str]
    note: str


# --------------------------------------------------------------------------- helpers

_ZERO = Decimal(0)


def _dec(value: Any, what: str) -> Decimal:
    """A finite Decimal from int, float, Decimal or numeric text; None is an error."""
    if value is None:
        raise BudgetEngineError(MISSING_INPUT, f"{what} is missing")
    if isinstance(value, bool):
        raise BudgetEngineError(INVALID_INPUT, f"{what} must be a number, not {value!r}")
    if isinstance(value, Decimal):
        d = value
    elif isinstance(value, int):
        d = Decimal(value)
    elif isinstance(value, float):
        d = Decimal(repr(value))  # shortest round-trip text: 0.1 -> Decimal("0.1")
    elif isinstance(value, str):
        try:
            d = Decimal(value.strip())
        except InvalidOperation:
            raise BudgetEngineError(
                INVALID_INPUT, f"{what} is not a number: {value!r}"
            ) from None
    else:
        raise BudgetEngineError(INVALID_INPUT, f"{what} is not a number: {value!r}")
    if not d.is_finite():
        raise BudgetEngineError(INVALID_INPUT, f"{what} is not finite: {value!r}")
    return d


def _round(value: Decimal | Fraction | int, places: int = 2) -> Decimal:
    """Exact half-up (away from zero) rounding to ``places`` decimals."""
    fr = Fraction(value)
    units = math.floor(abs(fr) * 10**places + Fraction(1, 2))
    return Decimal(-units if fr < 0 else units).scaleb(-places)


def _out(value: Decimal | Fraction | int) -> float:
    return float(_round(value))


def _opt(value: Decimal | Fraction | None) -> float | None:
    return None if value is None else _out(value)


def _pct(num: Decimal | Fraction, den: Decimal | Fraction) -> float | None:
    return None if den == 0 else _out(Fraction(num) * 100 / Fraction(den))


def _text(row: Mapping[str, Any], field: str, what: str, required: bool = True) -> str | None:
    value = row.get(field)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise BudgetEngineError(MISSING_INPUT, f"{what}: {field} is missing")
        return None
    return str(value).strip()


def _line_no(row: Mapping[str, Any], field: str, what: str, required: bool = True) -> str | None:
    """A document line number as one key, whatever type the source sent: ``1``, ``1.0``, ``"1"`` and ``"1.0"`` are
    line ``"1"``. A warehouse can hand a nullable integer column over as a float, and a ``"1.0"`` key would never
    meet the PO's ``"1"`` (every invoice would then look unmatched)."""
    value = row.get(field)
    if isinstance(value, float) and value != value:  # NaN: a missing value from a nullable column
        value = None
    text = _text({field: value}, field, what, required)
    if text is None:
        return None
    try:
        number = Decimal(text)
    except (InvalidOperation, ValueError):
        return text
    if number.is_finite() and number == number.to_integral_value():
        return str(int(number))
    return text


def _status(row: Mapping[str, Any], allowed: Iterable[str], what: str) -> str:
    status = str(_text(row, "status", what)).lower()
    if status not in allowed:
        raise BudgetEngineError(
            INVALID_INPUT, f"{what}: status {status!r} not in {sorted(allowed)}"
        )
    return status


def _amounts_by_code(values: Mapping[str, Any] | None, what: str) -> dict[str, Decimal]:
    out: dict[str, Decimal] = {}
    for code, value in (values or {}).items():
        out[str(code)] = _dec(value, f"{what}[{code}]")
    return out


# --------------------------------------------------------------------------- 1. spread

SPREAD_METHODS = ("even", "weights", "profile")


def spread(
    total: Any,
    periods: Sequence[str],
    method: str = "even",
    weights: Sequence[Any] | Mapping[str, Any] | None = None,
    decimals: int = 2,
) -> SpreadResult:
    """Spread ``total`` over ``periods``; the parts sum exactly to the rounded total.

    Rule: the total is rounded half-up to ``decimals``. Each period's exact share is
    ``total × weight / Σ weights`` (``even``: equal weights; ``weights`` and
    ``profile``: the caller's weights, a list aligned with ``periods`` or a mapping
    period → weight; ``profile`` is a named seasonal profile whose weights the
    caller passes). Shares are truncated toward zero to the smallest unit and the
    units left over go one each to the largest remainders (largest-remainder
    method; equal remainders: the later period first), so 100 over 3 gives 33.33,
    33.33, 33.34. A negative total spreads the same way with its sign. Weights must
    be finite, non-negative and not all zero. No plug line is ever added.
    """
    if isinstance(periods, (str, bytes)) or not isinstance(periods, Sequence):
        raise BudgetEngineError(INVALID_INPUT, "periods must be a list of period labels")
    labels = [str(p) for p in periods]
    if not labels:
        raise BudgetEngineError(MISSING_INPUT, "periods is empty")
    if len(set(labels)) != len(labels):
        raise BudgetEngineError(INVALID_INPUT, "periods contains duplicates")
    if isinstance(decimals, bool) or not isinstance(decimals, int) or decimals < 0:
        raise BudgetEngineError(INVALID_INPUT, "decimals must be an integer >= 0")
    if method not in SPREAD_METHODS:
        raise BudgetEngineError(INVALID_INPUT, f"method must be one of {SPREAD_METHODS}")

    if method == "even":
        if weights is not None:
            raise BudgetEngineError(INVALID_INPUT, "an even spread takes no weights")
        dweights = [Decimal(1)] * len(labels)
    else:
        if weights is None:
            raise BudgetEngineError(MISSING_INPUT, f"method {method!r} needs weights")
        if isinstance(weights, Mapping):
            keys = {str(k) for k in weights}
            if keys != set(labels):
                raise BudgetEngineError(
                    INVALID_INPUT, "weights must name exactly the spread periods"
                )
            by_label = {str(k): v for k, v in weights.items()}
            raw = [by_label[p] for p in labels]
        else:
            raw = list(weights)
            if len(raw) != len(labels):
                raise BudgetEngineError(
                    INVALID_INPUT, f"{len(raw)} weights for {len(labels)} periods"
                )
        dweights = [_dec(w, f"weight for {p}") for p, w in zip(labels, raw)]
        if any(w < 0 for w in dweights):
            raise BudgetEngineError(INVALID_INPUT, "weights must be non-negative")
        if all(w == 0 for w in dweights):
            raise BudgetEngineError(INVALID_INPUT, "weights must not all be zero")

    input_total = _dec(total, "total")
    quantum = Decimal(1).scaleb(-decimals)
    rounded_total = input_total.quantize(quantum, rounding=ROUND_HALF_UP)
    units = int(rounded_total.scaleb(decimals))
    sign = -1 if units < 0 else 1
    fweights = [Fraction(w) for w in dweights]
    wsum = sum(fweights)
    exact = [Fraction(abs(units)) * w / wsum for w in fweights]
    parts = [math.floor(e) for e in exact]
    left = abs(units) - sum(parts)
    order = sorted(range(len(labels)), key=lambda i: (exact[i] - parts[i], i), reverse=True)
    for i in order[:left]:
        parts[i] += 1

    return {
        "total": float(rounded_total),
        "input_total": float(input_total),
        "method": method,
        "decimals": decimals,
        "lines": [
            {
                "period": p,
                "weight": float(w),
                "amount": float(Decimal(sign * u).scaleb(-decimals)),
            }
            for p, w, u in zip(labels, dweights, parts)
        ],
    }


# --------------------------------------------------------------------------- 2. targets


def reconcile_targets(
    targets: Iterable[Mapping[str, Any]],
    lines: Iterable[Mapping[str, Any]],
    tolerance_pct: Any = 0,
    tolerance_abs: Any = 0,
) -> dict[str, Any]:
    """Compare top-down group targets with bottom-up submissions; never plug the gap.

    Per BU and line: ``bottom_up`` = Σ amount of the submitted lines (all periods),
    ``gap = bottom_up − target``, ``gap_pct = gap / |target| × 100`` (None when the
    target is 0). Status ``on_target`` when |gap| ≤ max(tolerance_abs,
    tolerance_pct % of |target|), else ``below`` / ``above`` (bottom-up below / above
    the target, signed amounts as stored); ``no_target`` (lines without a target) and
    ``no_submission`` (target without lines) keep the missing side None, not zero.
    Group totals per line add every target and every submitted line as they are,
    with the uncovered parts shown separately. Two targets for one BU and line are
    an error. Returns ``{rows, totals: {by_line, status_counts}, tolerance}``.
    """
    tol_pct = _dec(tolerance_pct, "tolerance_pct")
    tol_abs = _dec(tolerance_abs, "tolerance_abs")
    if tol_pct < 0 or tol_abs < 0:
        raise BudgetEngineError(INVALID_INPUT, "tolerances must be non-negative")

    tgt: dict[tuple[str, str], Decimal] = {}
    for i, t in enumerate(targets):
        what = f"target #{i}"
        key = (str(_text(t, "bu_id", what)), str(_text(t, "line", what)))
        if key in tgt:
            raise BudgetEngineError(INVALID_INPUT, f"two targets for BU {key[0]} line {key[1]}")
        tgt[key] = _dec(t.get("amount"), f"{what} amount")

    bottom: dict[tuple[str, str], Decimal] = {}
    periods: dict[tuple[str, str], set[str]] = {}
    for i, ln in enumerate(lines):
        what = f"line #{i}"
        key = (str(_text(ln, "bu_id", what)), str(_text(ln, "line", what)))
        period = str(_text(ln, "period", what))
        bottom[key] = bottom.get(key, _ZERO) + _dec(ln.get("amount"), f"{what} amount")
        periods.setdefault(key, set()).add(period)

    rows: list[TargetRow] = []
    counts: dict[str, int] = {}
    by_line: dict[str, dict[str, Any]] = {}
    for key in sorted(set(tgt) | set(bottom)):
        bu_id, line = key
        t = tgt.get(key)
        b = bottom.get(key)
        acc = by_line.setdefault(
            line,
            {"target": _ZERO, "bottom_up": _ZERO, "no_sub": _ZERO, "no_tgt": _ZERO, "bus": set()},
        )
        acc["bus"].add(bu_id)
        gap = gap_pct = None
        if t is not None and b is not None:
            gap = b - t
            gap_pct = _pct(gap, abs(t))
            tolerance = max(tol_abs, tol_pct * abs(t) / 100)
            status = "on_target" if abs(gap) <= tolerance else ("below" if gap < 0 else "above")
            acc["target"] += t
            acc["bottom_up"] += b
        elif t is not None:
            status = "no_submission"
            acc["target"] += t
            acc["no_sub"] += t
        else:
            status = "no_target"
            acc["bottom_up"] += b
            acc["no_tgt"] += b
        counts[status] = counts.get(status, 0) + 1
        rows.append(
            {
                "bu_id": bu_id,
                "line": line,
                "target": _opt(t),
                "bottom_up": _opt(b),
                "gap": _opt(gap),
                "gap_pct": gap_pct,
                "status": status,
                "period_count": len(periods.get(key, ())),
            }
        )

    totals = [
        {
            "line": line,
            "target": _out(acc["target"]),
            "bottom_up": _out(acc["bottom_up"]),
            "gap": _out(acc["bottom_up"] - acc["target"]),
            "gap_pct": _pct(acc["bottom_up"] - acc["target"], abs(acc["target"])),
            "target_without_submission": _out(acc["no_sub"]),
            "bottom_up_without_target": _out(acc["no_tgt"]),
            "bu_count": len(acc["bus"]),
        }
        for line, acc in sorted(by_line.items())
    ]
    return {
        "rows": rows,
        "totals": {"by_line": totals, "status_counts": counts},
        "tolerance": {"pct": float(tol_pct), "abs": float(tol_abs)},
    }


# --------------------------------------------------------------------------- 3. availability

DEFAULT_NEAR_EXHAUSTED_PCT = 90
DEFAULT_UNDERUSED_PCT_OF_ELAPSED = 50


def net_transfers(transfers: Iterable[Mapping[str, Any]]) -> dict[str, float]:
    """Net approved transfers per budget code: source −amount, destination +amount.

    Rows ``{source_code, dest_code, amount, status}``; only status ``approved``
    counts (requested, rejected or cancelled transfers move no budget).
    """
    net: dict[str, Decimal] = {}
    for i, t in enumerate(transfers):
        what = f"transfer #{i}"
        if str(_text(t, "status", what)).lower() != "approved":
            continue
        amount = _dec(t.get("amount"), f"{what} amount")
        if amount <= 0:
            raise BudgetEngineError(INVALID_INPUT, f"{what}: amount must be > 0")
        src = str(_text(t, "source_code", what))
        dst = str(_text(t, "dest_code", what))
        net[src] = net.get(src, _ZERO) - amount
        net[dst] = net.get(dst, _ZERO) + amount
    return {code: _out(v) for code, v in sorted(net.items())}


def _policy(near: Any, elapsed: Any, underused: Any) -> dict[str, Any]:
    near_d = _dec(near, "near_exhausted_pct")
    under_d = _dec(underused, "underused_pct_of_elapsed")
    if near_d < 0 or under_d < 0:
        raise BudgetEngineError(INVALID_INPUT, "thresholds must be non-negative")
    elapsed_d = None
    if elapsed is not None:
        elapsed_d = _dec(elapsed, "elapsed_share")
        if not 0 <= elapsed_d <= 1:
            raise BudgetEngineError(INVALID_INPUT, "elapsed_share must be between 0 and 1")
    return {"near": near_d, "elapsed": elapsed_d, "underused": under_d}


def _position(
    code: str,
    approved: Decimal,
    transfers: Decimal,
    actuals: Decimal,
    open_pr: Decimal,
    open_pr_reserved: Decimal,
    open_po: Decimal,
    pol: Mapping[str, Any],
) -> AvailabilityRow:
    budget = approved + transfers
    commitments = open_po + open_pr_reserved
    consumed = actuals + commitments
    available = budget - consumed
    utilisation = Fraction(consumed) * 100 / Fraction(budget) if budget > 0 else None
    if available < 0:
        status = "overspent"
    elif utilisation is not None and utilisation >= Fraction(pol["near"]):
        status = "near_exhausted"
    elif (
        pol["elapsed"] is not None
        and pol["elapsed"] > 0
        and utilisation is not None
        and utilisation <= Fraction(pol["underused"]) * Fraction(pol["elapsed"])
    ):
        status = "underused"
    else:
        status = "ok"
    return {
        "budget_code": code,
        "approved": _out(approved),
        "approved_transfers": _out(transfers),
        "budget": _out(budget),
        "booked_actuals": _out(actuals),
        "open_po": _out(open_po),
        "open_pr": _out(open_pr),
        "open_pr_reserved": _out(open_pr_reserved),
        "open_commitments": _out(commitments),
        "consumed": _out(consumed),
        "available": _out(available),
        "utilisation_pct": None if utilisation is None else _out(utilisation),
        "status": status,
    }


def availability(
    approved: Mapping[str, Any],
    transfers: Mapping[str, Any] | None,
    actuals: Mapping[str, Any] | None,
    commitments: Mapping[str, Any] | None,
    pr_reserves_budget: bool,
    *,
    near_exhausted_pct: Any = DEFAULT_NEAR_EXHAUSTED_PCT,
    elapsed_share: Any = None,
    underused_pct_of_elapsed: Any = DEFAULT_UNDERUSED_PCT_OF_ELAPSED,
) -> dict[str, Any]:
    """Budget position per budget code (spec L3 ``budget_available``, D3).

    ``available = approved + approved_transfers − booked_actuals − open_po
    − (open_pr if pr_reserves_budget)``. All inputs are keyed by budget code;
    ``transfers`` is the signed net of approved transfers (``net_transfers``),
    ``actuals`` the booked GL spend, ``commitments`` the ``by_budget_code`` of
    ``match_commitments`` (or that whole result). Because ``match_commitments``
    takes a converted PR out of ``pr_open`` and an invoiced amount out of
    ``po_open``, nothing is counted twice. ``utilisation_pct = consumed / budget
    × 100`` (None when the budget is ≤ 0). Status, first match wins:
    ``overspent`` (available < 0); ``near_exhausted`` (utilisation ≥
    ``near_exhausted_pct``); ``underused`` (only with ``elapsed_share`` in (0, 1]:
    utilisation ≤ ``underused_pct_of_elapsed`` % × elapsed_share × 100, e.g. ≤ 37.5 %
    at 75 % of the year with the default 50); else ``ok``. Cash is not an input.
    Returns ``{rows, totals, policy}``.
    """
    if not isinstance(pr_reserves_budget, bool):
        raise BudgetEngineError(INVALID_INPUT, "pr_reserves_budget must be true or false")
    pol = _policy(near_exhausted_pct, elapsed_share, underused_pct_of_elapsed)
    appr = _amounts_by_code(approved, "approved")
    trans = _amounts_by_code(transfers, "transfers")
    act = _amounts_by_code(actuals, "actuals")
    commit_map: Mapping[str, Any] = commitments or {}
    if isinstance(commit_map.get("by_budget_code"), Mapping):
        commit_map = commit_map["by_budget_code"]
    pr_open: dict[str, Decimal] = {}
    po_open: dict[str, Decimal] = {}
    for code, c in commit_map.items():
        if not isinstance(c, Mapping):
            raise BudgetEngineError(INVALID_INPUT, f"commitments[{code}] must be a mapping")
        pr_open[str(code)] = _dec(c.get("pr_open"), f"commitments[{code}].pr_open")
        po_open[str(code)] = _dec(c.get("po_open"), f"commitments[{code}].po_open")

    codes = sorted(set(appr) | set(trans) | set(act) | set(pr_open) | set(po_open))
    rows = []
    sums = {k: _ZERO for k in ("approved", "transfers", "actuals", "pr", "pr_res", "po")}
    for code in codes:
        pr = pr_open.get(code, _ZERO)
        pr_res = pr if pr_reserves_budget else _ZERO
        parts = {
            "approved": appr.get(code, _ZERO),
            "transfers": trans.get(code, _ZERO),
            "actuals": act.get(code, _ZERO),
            "pr": pr,
            "pr_res": pr_res,
            "po": po_open.get(code, _ZERO),
        }
        for k, v in parts.items():
            sums[k] += v
        rows.append(
            _position(
                code, parts["approved"], parts["transfers"], parts["actuals"],
                pr, pr_res, parts["po"], pol,
            )
        )
    budget = sums["approved"] + sums["transfers"]
    consumed = sums["actuals"] + sums["po"] + sums["pr_res"]
    status_counts: dict[str, int] = {}
    for r in rows:
        status_counts[r["status"]] = status_counts.get(r["status"], 0) + 1
    totals = {
        "approved": _out(sums["approved"]),
        "approved_transfers": _out(sums["transfers"]),
        "budget": _out(budget),
        "booked_actuals": _out(sums["actuals"]),
        "open_po": _out(sums["po"]),
        "open_pr": _out(sums["pr"]),
        "open_pr_reserved": _out(sums["pr_res"]),
        "open_commitments": _out(sums["po"] + sums["pr_res"]),
        "consumed": _out(consumed),
        "available": _out(budget - consumed),
        "utilisation_pct": _pct(consumed, budget) if budget > 0 else None,
        "status_counts": status_counts,
    }
    policy = {
        "pr_reserves_budget": pr_reserves_budget,
        "near_exhausted_pct": float(pol["near"]),
        "elapsed_share": None if pol["elapsed"] is None else float(pol["elapsed"]),
        "underused_pct_of_elapsed": float(pol["underused"]),
    }
    return {"rows": rows, "totals": totals, "policy": policy}


# --------------------------------------------------------------------------- 4. commitments

PR_STATUSES = ("open", "approved", "converted", "cancelled")
PO_STATUSES = ("open", "partially_received", "received", "closed", "cancelled")
INVOICE_STATUSES = ("posted", "reversed")


def match_commitments(
    prs: Iterable[Mapping[str, Any]],
    pos: Iterable[Mapping[str, Any]],
    grs: Iterable[Mapping[str, Any]],
    invoices: Iterable[Mapping[str, Any]],
) -> dict[str, Any]:
    """PR line → PO line → goods receipt → invoice lineage with open commitments (FIN-04).

    Rules, each amount counted once:
    * PR open = PR amount − Σ amounts of the non-cancelled PO lines that reference it
      (floored at 0) while the PR is ``open``/``approved``; a ``converted`` or
      ``cancelled`` PR is not open. A converted amount therefore sits in the PO only.
    * PO open commitment = PO amount − invoiced, floored at 0 and capped at the PO
      amount. ``cancelled`` PO: 0 (it contributes nothing). ``closed`` PO: 0, the
      remainder is reported as ``released``. Invoiced above the PO amount is the
      exception ``over_invoiced``, never a negative commitment.
    * Invoiced = Σ posted invoices; a ``reversed`` invoice does not count. Rows with
      one invoice_id are the exception ``duplicate_invoice`` (once) and count once:
      the first row, or nothing if any of them is reversed. An invoice without a
      (known) PO line is ``unmatched_invoice`` and is in no budget code.
    * Received = Σ goods receipts minus their reversals (a row with
      ``reversal_of_gr_id`` cancels up to its |amount| of the original receipt).
      Received above invoiced is ``received_not_invoiced`` (GR/IR to accrue).
    * A PO line without a PR is allowed and flagged ``no_pr``.
    So per PO line ``open_commitment + min(invoiced, po_amount) ≤ po_amount``, and an
    amount is never in both ``pr_open`` and ``po_open`` nor in both ``po_open`` and
    the invoiced (booked) actuals.
    Returns ``{po_lines, pr_lines, by_budget_code, exceptions, totals}``.
    """
    exceptions: list[CommitmentException] = []

    def flag(kind: str, message: str, amount: Decimal | None = None, **ref: Any) -> None:
        exceptions.append(
            {
                "kind": kind,
                "message": message,
                "amount": _opt(amount),
                "budget_code": ref.get("budget_code"),
                "po_id": ref.get("po_id"),
                "po_line_no": ref.get("po_line_no"),
                "invoice_id": ref.get("invoice_id"),
                "gr_id": ref.get("gr_id"),
            }
        )

    # PR lines
    pr_lines: dict[tuple[str, str], dict[str, Any]] = {}
    for i, pr in enumerate(prs):
        what = f"PR line #{i}"
        key = (str(_text(pr, "pr_id", what)), str(_line_no(pr, "pr_line_no", what)))
        status = _status(pr, PR_STATUSES, what)
        amount = _dec(pr.get("amount"), f"{what} amount")
        code = str(_text(pr, "budget_code", what))
        if amount < 0:
            raise BudgetEngineError(INVALID_INPUT, f"{what}: amount must be >= 0")
        if key in pr_lines:
            flag("duplicate_pr_line", f"{key[0]} · line {key[1]} appears twice; counted once",
                 amount, budget_code=code)
            continue
        pr_lines[key] = {"pr_id": key[0], "pr_line_no": key[1], "budget_code": code,
                         "amount": amount, "status": status, "converted": _ZERO}

    # PO lines
    po_lines: dict[tuple[str, str], dict[str, Any]] = {}
    for i, po in enumerate(pos):
        what = f"PO line #{i}"
        key = (str(_text(po, "po_id", what)), str(_line_no(po, "po_line_no", what)))
        status = _status(po, PO_STATUSES, what)
        amount = _dec(po.get("amount"), f"{what} amount")
        code = str(_text(po, "budget_code", what))
        if amount < 0:
            raise BudgetEngineError(INVALID_INPUT, f"{what}: amount must be >= 0")
        ref = {"budget_code": code, "po_id": key[0], "po_line_no": key[1]}
        if key in po_lines:
            flag("duplicate_po_line", f"{key[0]} · line {key[1]} appears twice; counted once",
                 amount, **ref)
            continue
        pr_id = _text(po, "pr_id", what, required=False)
        pr_line_no = _line_no(po, "pr_line_no", what, required=False)
        flags: list[str] = []
        pr_ref = None
        if pr_id is None:
            flags.append("no_pr")
        elif (pr_id, pr_line_no) not in pr_lines:
            flags.append("pr_not_found")
        else:
            pr_ref = pr_lines[(pr_id, str(pr_line_no))]
            pr_ref.setdefault("po_keys", []).append(key)
            if pr_ref["status"] == "cancelled":
                flags.append("pr_cancelled")
            if status != "cancelled":
                pr_ref["converted"] += amount
        po_lines[key] = {"ref": ref, "status": status, "amount": amount,
                         "supplier_name": _text(po, "supplier_name", what, required=False),
                         "flags": flags, "pr": pr_ref, "gr": [], "invoices": [],
                         "invoiced": _ZERO, "received": _ZERO, "exceptions": []}

    # Goods receipts and their reversals
    receipts: dict[str, dict[str, Any]] = {}
    reversals: list[dict[str, Any]] = []
    seen_gr: set[str] = set()
    for i, gr in enumerate(grs):
        what = f"goods receipt #{i}"
        gr_id = str(_text(gr, "gr_id", what))
        amount = _dec(gr.get("amount"), f"{what} amount")
        po_key = (str(_text(gr, "po_id", what)), str(_line_no(gr, "po_line_no", what)))
        if gr_id in seen_gr:
            flag("duplicate_gr", f"goods receipt {gr_id} appears twice; counted once",
                 amount, gr_id=gr_id, po_id=po_key[0], po_line_no=po_key[1])
            continue
        seen_gr.add(gr_id)
        rev_of = _text(gr, "reversal_of_gr_id", what, required=False)
        row = {"gr_id": gr_id, "po_key": po_key, "amount": amount,
               "reversed": _ZERO, "reversed_by": [], "reversal_of": rev_of}
        if rev_of:
            reversals.append(row)
        else:
            receipts[gr_id] = row
    for rev in reversals:
        orig = receipts.get(rev["reversal_of"])
        if orig is None:
            flag("orphan_gr_reversal",
                 f"reversal {rev['gr_id']} names unknown receipt {rev['reversal_of']}",
                 rev["amount"], gr_id=rev["gr_id"])
            continue
        portion = min(abs(rev["amount"]), max(orig["amount"] - orig["reversed"], _ZERO))
        orig["reversed"] += portion
        orig["reversed_by"].append(rev["gr_id"])
    for gr in receipts.values():
        line = po_lines.get(gr["po_key"])
        net = gr["amount"] - gr["reversed"]
        if line is None:
            flag("unmatched_gr", f"goods receipt {gr['gr_id']} has no known PO line", net,
                 gr_id=gr["gr_id"], po_id=gr["po_key"][0], po_line_no=gr["po_key"][1])
            continue
        line["received"] += net
        line["gr"].append({"gr_id": gr["gr_id"], "amount": _out(gr["amount"]),
                           "reversed": _out(gr["reversed"]), "net": _out(net),
                           "reversed_by": list(gr["reversed_by"])})

    # Invoices
    groups: dict[str, list[dict[str, Any]]] = {}
    for i, inv in enumerate(invoices):
        what = f"invoice #{i}"
        inv_id = str(_text(inv, "invoice_id", what))
        groups.setdefault(inv_id, []).append({
            "status": _status(inv, INVOICE_STATUSES, what),
            "amount": _dec(inv.get("amount"), f"{what} amount"),
            "po_id": _text(inv, "po_id", what, required=False),
            "po_line_no": _line_no(inv, "po_line_no", what, required=False),
            "gl_journal_id": _text(inv, "gl_journal_id", what, required=False),
        })
    unmatched = _ZERO
    for inv_id, rows in groups.items():
        first = rows[0]
        counted = all(r["status"] == "posted" for r in rows)
        if len(rows) > 1:
            differ = len({(r["po_id"], r["po_line_no"], r["amount"]) for r in rows}) > 1
            flag("duplicate_invoice",
                 f"invoice {inv_id} appears {len(rows)} times; counted once"
                 + (" (rows differ; the first is used)" if differ else ""),
                 first["amount"], invoice_id=inv_id, po_id=first["po_id"],
                 po_line_no=first["po_line_no"])
        line = po_lines.get((first["po_id"], first["po_line_no"])) if first["po_id"] else None
        if line is None:
            if counted:
                unmatched += first["amount"]
                reason = "has no PO" if not first["po_id"] else "names an unknown PO line"
                flag("unmatched_invoice", f"invoice {inv_id} {reason}", first["amount"],
                     invoice_id=inv_id, po_id=first["po_id"], po_line_no=first["po_line_no"])
            continue
        if counted:
            line["invoiced"] += first["amount"]
        line["invoices"].append({"invoice_id": inv_id, "amount": _out(first["amount"]),
                                 "status": "posted" if counted else "reversed",
                                 "counted": counted, "gl_journal_id": first["gl_journal_id"],
                                 "rows": len(rows)})

    # Open commitments per PO line
    out_lines: list[POLineResult] = []
    by_code: dict[str, dict[str, Decimal]] = {}

    def code_acc(code: str) -> dict[str, Decimal]:
        return by_code.setdefault(code, {"pr_open": _ZERO, "po_open": _ZERO,
                                         "invoiced": _ZERO, "received": _ZERO})

    for line in po_lines.values():
        ref, amount, invoiced, received = (line["ref"], line["amount"],
                                           line["invoiced"], line["received"])
        remainder = min(max(amount - invoiced, _ZERO), amount)
        released = _ZERO
        if line["status"] == "cancelled":
            open_commitment = _ZERO
            if invoiced != 0:
                line["exceptions"].append("invoice_on_cancelled_po")
                flag("invoice_on_cancelled_po", f"{ref['po_id']} · line {ref['po_line_no']} is "
                     "cancelled but has posted invoices", invoiced, **ref)
        elif line["status"] == "closed":
            open_commitment, released = _ZERO, remainder
        else:
            open_commitment = remainder
        if line["status"] != "cancelled":
            if invoiced > amount:
                line["exceptions"].append("over_invoiced")
                flag("over_invoiced", f"{ref['po_id']} · line {ref['po_line_no']} invoiced "
                     "above its amount", invoiced - amount, **ref)
            if received > invoiced:
                line["exceptions"].append("received_not_invoiced")
                flag("received_not_invoiced", f"{ref['po_id']} · line {ref['po_line_no']} "
                     "received but not yet invoiced", received - invoiced, **ref)
        if line["status"] in ("cancelled", "closed"):
            status = line["status"]
        elif invoiced > amount:
            status = "over_invoiced"
        elif invoiced == amount and amount > 0:
            status = "invoiced"
        elif invoiced > 0:
            status = "partially_invoiced"
        else:
            status = "open"
        acc = code_acc(ref["budget_code"])
        acc["po_open"] += open_commitment
        acc["invoiced"] += invoiced
        acc["received"] += received
        pr = line["pr"]
        out_lines.append({
            "po_id": ref["po_id"], "po_line_no": ref["po_line_no"],
            "budget_code": ref["budget_code"], "supplier_name": line["supplier_name"],
            "source_status": line["status"], "po_amount": _out(amount),
            "received": _out(received), "invoiced": _out(invoiced),
            "open_commitment": _out(open_commitment), "released": _out(released),
            "status": status, "flags": line["flags"], "exceptions": line["exceptions"],
            "lineage": {
                "pr": None if pr is None else {
                    "pr_id": pr["pr_id"], "pr_line_no": pr["pr_line_no"],
                    "amount": _out(pr["amount"]), "status": pr["status"]},
                "gr": line["gr"], "invoices": line["invoices"]},
        })

    out_prs = []
    for pr in pr_lines.values():
        open_amount = (max(pr["amount"] - pr["converted"], _ZERO)
                       if pr["status"] in ("open", "approved") else _ZERO)
        code_acc(pr["budget_code"])["pr_open"] += open_amount
        out_prs.append({"pr_id": pr["pr_id"], "pr_line_no": pr["pr_line_no"],
                        "budget_code": pr["budget_code"], "amount": _out(pr["amount"]),
                        "status": pr["status"], "converted_to_po": _out(pr["converted"]),
                        "open": _out(open_amount),
                        "po_lines": [{"po_id": k[0], "po_line_no": k[1]}
                                     for k in pr.get("po_keys", [])]})

    totals = {k: _out(sum((a[k] for a in by_code.values()), _ZERO))
              for k in ("pr_open", "po_open", "invoiced", "received")}
    totals["unmatched_invoiced"] = _out(unmatched)
    return {
        "po_lines": out_lines,
        "pr_lines": out_prs,
        "by_budget_code": {code: {k: _out(v) for k, v in acc.items()}
                           for code, acc in sorted(by_code.items())},
        "exceptions": exceptions,
        "totals": totals,
    }


# --------------------------------------------------------------------------- 5. variance bridge

_FORMULAS = {
    "total": "actual − budget",
    "volume": "(ΣAV − ΣBV) × budget average price, budget average price = Σ(BV×BP) / ΣBV;"
              " per key k: (ΣAV × BV_k/ΣBV − BV_k) × BP_k",
    "mix": "Σ_k (AV_k − ΣAV × BV_k/ΣBV) × BP_k: actual volume at actual mix minus at"
           " budget mix, valued at budget prices",
    "price": "Σ_k (AP_k − BP_k) × AV_k",
    "residual": "total − (volume + price + mix): variance outside the detail rows,"
                " incomplete rows and cent rounding",
}
_FORMULA_VOLUME_NO_MIX = "Σ_k (AV_k − BV_k) × BP_k (mix not separated; it is inside volume)"


def variance_bridge(
    actual: Any,
    budget: Any,
    detail: Iterable[Mapping[str, Any]] | None = None,
) -> VarianceBridge:
    """Calculated variance contributions: volume + price + mix + residual = actual − budget.

    Detail rows ``{key, actual_volume, actual_price, budget_volume, budget_price,
    unit?}`` (AV, AP, BV, BP). Standard mix decomposition, exact arithmetic:
    volume = (ΣAV − ΣBV) × BP̄ with BP̄ = Σ(BV×BP)/ΣBV (the user's (AV − BV) × BP on
    totals); mix = Σ_k (AV_k − ΣAV × BV_k/ΣBV) × BP_k; price = Σ_k (AP_k − BP_k) × AV_k;
    so volume + mix = Σ_k (AV_k − BV_k) × BP_k and volume + mix + price =
    Σ AV×AP − Σ BV×BP. Each component is rounded to cents and ``residual = total −
    (volume + price + mix)`` so the four add up to the total exactly; the residual
    holds what the detail does not explain. When volumes are in different units or
    ΣBV = 0, mix cannot be separated: mix is None and volume = Σ_k (AV_k − BV_k) × BP_k.
    A detail row with a missing value is left out (its effect stays in the residual)
    and listed. Without detail only the total is returned, with a note: a
    decomposition needs volume and price data and is never estimated. These are
    calculated contributions, not causal explanations (spec D4, L6).
    """
    a = _dec(actual, "actual")
    b = _dec(budget, "budget")
    total = _round(a - b)
    result: VarianceBridge = {
        "actual": _out(a), "budget": _out(b), "total_variance": float(total),
        "basis": "calculated_contribution", "decomposed": False, "components": None,
        "explained_actual": None, "explained_budget": None, "by_key": [],
        "excluded_keys": [], "formulas": {"total": _FORMULAS["total"]},
        "note": "",
    }
    rows = list(detail or [])
    if not rows:
        result["note"] = ("Only the total variance is calculated: a price/volume/mix "
                          "decomposition needs volume and price data per key.")
        return result

    fields = ("actual_volume", "actual_price", "budget_volume", "budget_price")
    usable: list[tuple[str, dict[str, Fraction], str | None]] = []
    seen: set[str] = set()
    for i, row in enumerate(rows):
        key = str(_text(row, "key", f"detail row #{i}"))
        if key in seen:
            raise BudgetEngineError(INVALID_INPUT, f"detail key {key!r} appears twice")
        seen.add(key)
        if any(row.get(f) is None for f in fields):
            result["excluded_keys"].append(key)
            continue
        vals = {f: Fraction(_dec(row[f], f"detail {key} {f}")) for f in fields}
        usable.append((key, vals, _text(row, "unit", key, required=False)))
    if not usable:
        result["note"] = ("No detail row has volume and price for both actual and budget; "
                          "only the total variance is calculated.")
        return result

    taq = sum((v["actual_volume"] for _, v, _ in usable), Fraction(0))
    tbq = sum((v["budget_volume"] for _, v, _ in usable), Fraction(0))
    units = {u for _, _, u in usable if u is not None}
    mixed_units = len(units) > 1
    mix_ok = not mixed_units and tbq != 0

    vol_t = mix_t = price_t = Fraction(0)
    explained_a = explained_b = Fraction(0)
    by_key = []
    for key, v, _unit in usable:
        av, ap, bv, bp = (v["actual_volume"], v["actual_price"],
                          v["budget_volume"], v["budget_price"])
        price = (ap - bp) * av
        if mix_ok:
            at_budget_mix = taq * bv / tbq
            vol = (at_budget_mix - bv) * bp
            mix: Fraction | None = (av - at_budget_mix) * bp
            mix_t += mix
        else:
            vol = (av - bv) * bp
            mix = None
        vol_t += vol
        price_t += price
        explained_a += av * ap
        explained_b += bv * bp
        by_key.append({"key": key, "actual": _out(av * ap), "budget": _out(bv * bp),
                       "volume": _out(vol), "price": _out(price), "mix": _opt(mix)})

    volume_r, price_r = _round(vol_t), _round(price_t)
    mix_r = _round(mix_t) if mix_ok else None
    residual = total - volume_r - price_r - (mix_r if mix_r is not None else _ZERO)
    formulas = dict(_FORMULAS)
    notes = []
    if not mix_ok:
        formulas["volume"] = _FORMULA_VOLUME_NO_MIX
        formulas["mix"] = "not separated"
        notes.append("Mix is not separated: " + (
            "detail volumes are in different units." if mixed_units
            else "budget volume is zero."))
    if result["excluded_keys"]:
        notes.append("Rows without complete volume and price stay in the residual: "
                     + ", ".join(result["excluded_keys"]) + ".")
    result.update({
        "decomposed": True,
        "components": {"volume": float(volume_r), "price": float(price_r),
                       "mix": None if mix_r is None else float(mix_r),
                       "residual": float(residual)},
        "explained_actual": _out(explained_a),
        "explained_budget": _out(explained_b),
        "by_key": by_key,
        "formulas": formulas,
        "note": " ".join(notes) or "Calculated contributions; causes are not inferred here.",
    })
    return result


# --------------------------------------------------------------------------- 6. materiality


def materiality(
    variance: Any, budget: Any, pct_threshold: Any, abs_threshold: Any
) -> tuple[bool, str]:
    """Material when |variance| ≥ abs_threshold AND |variance| ≥ pct_threshold % of |budget|.

    Both tests must pass (thresholds are configured settings, non-negative). With a
    budget of 0 the percentage test always passes, so the absolute test decides.
    Returns ``(material, reason)`` with the figures of both tests spelled out.
    """
    v = abs(_dec(variance, "variance"))
    b = abs(_dec(budget, "budget"))
    p = _dec(pct_threshold, "pct_threshold")
    t = _dec(abs_threshold, "abs_threshold")
    if p < 0 or t < 0:
        raise BudgetEngineError(INVALID_INPUT, "materiality thresholds must be non-negative")
    floor = b * p / 100
    abs_ok, pct_ok = v >= t, v >= floor
    material = abs_ok and pct_ok
    reason = (
        f"{'material' if material else 'not material'}: |variance| {_round(v):,} "
        f"{'≥' if abs_ok else '<'} absolute threshold {_round(t):,} and "
        f"{'≥' if pct_ok else '<'} {p.normalize():f}% of |budget| {_round(b):,} "
        f"= {_round(floor):,} (rule: material only when both tests pass)"
    )
    return material, reason


# --------------------------------------------------------------------------- 7. transfers


def _positions(
    position_by_code: Mapping[str, Any] | Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Mapping[str, Any]], dict[str, Any]]:
    policy: dict[str, Any] = {}
    rows: Any = position_by_code
    if isinstance(position_by_code, Mapping) and isinstance(position_by_code.get("rows"), list):
        rows = position_by_code["rows"]
        policy = dict(position_by_code.get("policy") or {})
    if isinstance(rows, Mapping):
        return {str(k): v for k, v in rows.items()}, policy
    return {str(_text(r, "budget_code", "position")): r for r in rows}, policy


def transfer_effect(
    position_by_code: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    source_code: str,
    dest_code: str,
    amount: Any,
) -> dict[str, Any]:
    """Before/after budget position of a transfer from ``source_code`` to ``dest_code``.

    ``position_by_code``: the result of ``availability`` (its policy is reused for the
    after-status) or its rows, as a list or keyed by budget code. Refusals come back
    as ``ok: False`` with ``error``: ``INVALID_AMOUNT`` (amount not > 0 or more than
    2 decimals), ``SAME_CODE``, ``NOT_FOUND`` (a code without a position) or
    ``INSUFFICIENT_AVAILABLE`` (amount above the source's available budget, which
    already counts actuals and open commitments). Nothing is applied here; the
    caller records an approved transfer. Total budget is unchanged by a transfer.
    """
    positions, policy = _positions(position_by_code)
    src, dst = str(source_code), str(dest_code)
    result: dict[str, Any] = {"ok": False, "error": None, "message": "", "amount": None,
                              "source": {"budget_code": src, "before": positions.get(src),
                                         "after": None},
                              "dest": {"budget_code": dst, "before": positions.get(dst),
                                       "after": None}}

    def refuse(code: str, message: str) -> dict[str, Any]:
        result.update({"error": code, "message": message})
        return result

    try:
        amt = _dec(amount, "amount")
    except BudgetEngineError as exc:
        return refuse(INVALID_AMOUNT, exc.message)
    if amt <= 0:
        return refuse(INVALID_AMOUNT, "the transfer amount must be greater than 0")
    if amt != _round(amt):
        return refuse(INVALID_AMOUNT, "the transfer amount has more than 2 decimals")
    result["amount"] = _out(amt)
    if src == dst:
        return refuse(SAME_CODE, "source and destination are the same budget code")
    for code in (src, dst):
        if code not in positions:
            return refuse(NOT_FOUND, f"no budget position for code {code}")
    src_available = _dec(positions[src].get("available"), f"{src}.available")
    if amt > src_available:
        return refuse(INSUFFICIENT_AVAILABLE,
                      f"amount {_round(amt):,} exceeds the available budget "
                      f"{_round(src_available):,} of {src}")

    pol = _policy(policy.get("near_exhausted_pct", DEFAULT_NEAR_EXHAUSTED_PCT),
                  policy.get("elapsed_share"),
                  policy.get("underused_pct_of_elapsed", DEFAULT_UNDERUSED_PCT_OF_ELAPSED))

    def after(code: str, delta: Decimal) -> AvailabilityRow:
        p = positions[code]
        return _position(
            code, _dec(p.get("approved"), f"{code}.approved"),
            _dec(p.get("approved_transfers"), f"{code}.approved_transfers") + delta,
            _dec(p.get("booked_actuals"), f"{code}.booked_actuals"),
            _dec(p.get("open_pr"), f"{code}.open_pr"),
            _dec(p.get("open_pr_reserved"), f"{code}.open_pr_reserved"),
            _dec(p.get("open_po"), f"{code}.open_po"), pol)

    result["source"]["after"] = after(src, -amt)
    result["dest"]["after"] = after(dst, amt)
    result.update({"ok": True, "message": f"moves {_round(amt):,} from {src} to {dst}"})
    return result


# --------------------------------------------------------------------------- 8. exceptions

_EXCEPTION_ORDER = {"overspent": 0, "near_exhausted": 1, "underused": 2}


def top_exceptions(
    availability_rows: Mapping[str, Any] | Sequence[Mapping[str, Any]], n: int = 5
) -> list[dict[str, Any]]:
    """The ``n`` largest budget exceptions: overspent, near_exhausted, underused.

    Input: the result of ``availability`` or its rows. Ranked by |available| (the
    overspend, or the budget left), largest first; ties by status (overspent,
    near_exhausted, underused) and then code. ``ok`` rows are not exceptions.
    """
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise BudgetEngineError(INVALID_INPUT, "n must be an integer >= 0")
    rows = availability_rows
    if isinstance(rows, Mapping):
        rows = rows.get("rows") or []
    picked = []
    for r in rows:
        status = r.get("status")
        if status not in _EXCEPTION_ORDER:
            continue
        available = _dec(r.get("available"), f"{r.get('budget_code')}.available")
        picked.append((abs(available), status, str(r.get("budget_code")), r))
    picked.sort(key=lambda x: (-x[0], _EXCEPTION_ORDER[x[1]], x[2]))
    return [
        {"budget_code": code, "status": status, "exception_amount": _out(size),
         "available": r.get("available"), "budget": r.get("budget"),
         "consumed": r.get("consumed"), "utilisation_pct": r.get("utilisation_pct")}
        for size, status, code, r in picked[:n]
    ]
