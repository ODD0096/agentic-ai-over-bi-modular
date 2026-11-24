"""Budget Submission arithmetic (Step 07 §5): pure ``Decimal`` functions, no database, no model.

* amounts: exact currency units to the cent, signed by profit effect (income positive, expense negative, §4.4); a
  month the owner did not give is MISSING, never zero (§5.4.4); an explicit zero is a value;
* the leaf grain is (cost centre, account, period) inside one business unit; the entity and the planning line are
  derived from the master data (§4.2), never from the client;
* the FY calendar is exactly Jan–Dec of the fiscal year (a 10-month horizon is invalid, §5.2); the bridge months
  between the actuals cutoff and the FY are listed, never summed into the FY (BD-011);
* the annual-to-month spread is the existing engine's largest-remainder ``spread`` (cent-exact, signed, no plug);
* P&L summaries (§5.1): gross profit, EBITDA, EBIT; the EBITDA margin only when revenue is positive;
* target gaps (§5.3): ``gap = bottom-up − approved target`` per business unit and metric, a missing side stays None
  (no submission is never a zero gap); the comparison of submitted units is kept apart from the targets without a
  submission;
* the G2 completion manifest (§3.4, §6.3) and the G3 candidate tie-outs (§5.7, §8.4).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Iterable, Mapping

from auto_ontology.server.targets import calc as tcalc
from modules.budgeting_fpa.engine import budget as engine_budget

CENT = tcalc.CENT
ZERO = Decimal(0)
ENGINE = "budget-calc-1"
MIN_REASON = 10
CalcError = tcalc.CalcError
chash = tcalc.chash
money = tcalc.money
s = tcalc.s
month_label = tcalc.month_label

#: the planning lines a business unit budgets (interest and tax are group treasury and tax lines, not a unit's)
REVENUE_LINES = ("revenue",)
COST_LINES = ("cogs", "personnel", "other_opex", "depreciation")
LINE_LABELS = {
    "revenue": "Revenue",
    "cogs": "Cost of sales",
    "personnel": "Personnel",
    "other_opex": "Other operating costs",
    "depreciation": "Depreciation",
}
#: the BU targets a submission is compared with (approved target metric → the planning lines that form it)
TARGET_METRICS = {
    "REV_FY": ("revenue",),
    "EBITDA_FY": ("revenue", "cogs", "personnel", "other_opex"),
}
TARGET_LABELS = {"REV_FY": "Revenue", "EBITDA_FY": "EBITDA", "CAPEX_FY": "CAPEX"}

Key = tuple[str, str, str]  # (cost_center_id, account_id, period)


def fy_periods(fy: int) -> list[str]:
    return [f"{fy}-{m:02d}" for m in range(1, 13)]


def calendar(fy: int, cutoff: str) -> dict[str, Any]:
    c = tcalc.calendar(fy, cutoff)
    return {
        "fiscal_year": fy,
        "actuals_cutoff": cutoff,
        "budget_periods": c["reported_target_periods"],
        "bridge_periods": c["bridge_periods"],
        "label": c["label"],
    }


def calendar_problems(cal: dict[str, Any]) -> list[str]:
    return tcalc.calendar_problems(
        {
            "fiscal_year": cal.get("fiscal_year"),
            "reported_target_periods": cal.get("budget_periods"),
            "actuals_cutoff": cal.get("actuals_cutoff"),
        }
    )


# ----------------------------------------------------------------------------------------------- input


def reason(v: Any, what: str = "reason") -> str:
    r = str(v or "").strip()
    if len(r) < MIN_REASON:
        raise CalcError(
            "MISSING_INPUT", f"Give a {what} of at least {MIN_REASON} characters."
        )
    return r


def line_of(account: Mapping[str, Any] | None) -> str | None:
    if not account or str(account.get("statement") or "").upper() != "PL":
        return None
    ln = str(account.get("line") or "")
    return ln if ln in REVENUE_LINES + COST_LINES else None


def check_change(
    ch: Mapping[str, Any],
    unit: Mapping[str, Any],
    accounts: Mapping[str, Mapping[str, Any]],
    periods: list[str],
) -> tuple[Key, Decimal | None, str]:
    """One line change of a batch, validated against the trusted registries (§7.2): the cost centre is one of the
    unit's, the account a P&L account on a unit budget line, the period a month of the FY, the amount a signed money
    amount whose sign follows the line (income ≥ 0, expense ≤ 0). ``amount: null`` removes the month's value (missing,
    not zero). Returns (key, amount, line)."""
    cc = str(ch.get("cost_center_id") or "")
    acct = str(ch.get("account_id") or "")
    per = str(ch.get("period") or "")
    if cc not in unit["cost_center_ids"]:
        raise CalcError(
            "SCOPE_CONFLICT",
            "That cost centre is not one of this business unit's cost centres.",
            cost_center_id=cc,
        )
    a = accounts.get(acct)
    line = line_of(a)
    if line is None:
        raise CalcError(
            "INVALID_ACCOUNT_PERIOD",
            "That account is not a profit-and-loss account a business unit budgets (interest, tax and balance-sheet "
            "accounts are not budgeted here).",
            account_id=acct,
        )
    if per not in periods:
        raise CalcError(
            "INVALID_ACCOUNT_PERIOD",
            f"{per or 'The period'} is not a month of the fiscal year ({periods[0]} – {periods[-1]}); closed months "
            "are actuals and never budgeted.",
            period=per,
        )
    amt = money(ch.get("amount"), "amount")
    if amt is not None:
        if line in REVENUE_LINES and amt < 0:
            raise CalcError(
                "UNSUPPORTED_SIGN",
                "Revenue is entered positive (its effect on profit).",
                period=per,
            )
        if line in COST_LINES and amt > 0:
            raise CalcError(
                "UNSUPPORTED_SIGN",
                "Costs are entered negative (their effect on profit): a spend of 100 is −100.",
                period=per,
            )
    return (cc, acct, per), amt, line


def apply_changes(
    lines: Mapping[Key, Decimal], changes: Iterable[tuple[Key, Decimal | None, str]]
) -> dict[Key, Decimal]:
    out = dict(lines)
    seen: set[Key] = set()
    for k, amt, _line in changes:
        if k in seen:
            raise CalcError(
                "DUPLICATE_LINE",
                "The batch changes one month of one line twice.",
                key=list(k),
            )
        seen.add(k)
        if amt is None:
            out.pop(k, None)
        else:
            out[k] = amt
    return out


def spread(
    annual: Any, periods: list[str], method: str, weights: list[Any] | None = None
) -> list[Decimal]:
    """The engine's exact spread (largest remainder, signed, no plug) in Decimal; Σ months == annual to the cent."""
    total = money(annual, "annual amount")
    if total is None:
        raise CalcError("MISSING_INPUT", "Give the annual amount.")
    if method not in ("even", "weights"):
        raise CalcError("BAD_REQUEST", "The spread method is even or weights.")
    if method == "weights":
        if not weights or len(weights) != len(periods):
            raise CalcError(
                "INVALID_WEIGHT", f"Give one weight per month ({len(periods)})."
            )
        ws = []
        for w in weights:
            try:
                d = Decimal(str(w))
            except Exception as exc:  # noqa: BLE001
                raise CalcError("INVALID_WEIGHT", "A weight is not a number.") from exc
            if not d.is_finite() or d < 0:
                raise CalcError(
                    "INVALID_WEIGHT", "Weights are finite and not negative."
                )
            ws.append(d)
        if sum(ws, ZERO) <= 0:
            raise CalcError("INVALID_WEIGHT", "The weights are all zero.")
    try:
        r = engine_budget.spread(
            total, periods, "even" if method == "even" else "weights", weights
        )
    except engine_budget.BudgetEngineError as exc:
        raise CalcError("INVALID_WEIGHT", str(exc)) from exc
    parts = [Decimal(str(x["amount"])).quantize(CENT) for x in r["lines"]]
    if (
        sum(parts, ZERO) != total
    ):  # the engine's contract, re-checked in Decimal: never a plug
        raise CalcError(
            "SPREAD_DOES_NOT_TIE", "The spread does not tie to the annual amount."
        )
    return parts


def line_set_hash(lines: Mapping[Key, Decimal]) -> str:
    return chash(sorted([list(k) + [s(v)] for k, v in lines.items()]))


def lines_to_json(lines: Mapping[Key, Decimal]) -> list[dict[str, Any]]:
    return [
        {"cost_center_id": k[0], "account_id": k[1], "period": k[2], "amount": s(v)}
        for k, v in sorted(lines.items())
    ]


def lines_from_json(rows: Iterable[Mapping[str, Any]]) -> dict[Key, Decimal]:
    return {
        (str(r["cost_center_id"]), str(r["account_id"]), str(r["period"])): Decimal(
            str(r["amount"])
        ).quantize(CENT)
        for r in rows
    }


# ----------------------------------------------------------------------------------------------- totals


def by_line(
    lines: Mapping[Key, Decimal], accounts: Mapping[str, Mapping[str, Any]]
) -> dict[str, Decimal]:
    out: dict[str, Decimal] = {}
    for (_cc, acct, _p), v in lines.items():
        ln = line_of(accounts.get(acct)) or "unmapped"
        out[ln] = out.get(ln, ZERO) + v
    return out


def pl(by: Mapping[str, Decimal]) -> dict[str, Any]:
    """§5.1 P&L summaries from signed line totals; a line nobody budgeted is absent (None), not zero."""

    def g(ln: str) -> Decimal | None:
        return by.get(ln)

    def add(*lns: str) -> Decimal | None:
        if all(g(x) is None for x in lns):
            return None
        return sum((g(x) or ZERO for x in lns), ZERO)

    rev = g("revenue")
    ebitda = add("revenue", "cogs", "personnel", "other_opex")
    margin = None
    margin_status = "UNDEFINED_DENOMINATOR"
    if rev is not None and rev > 0 and ebitda is not None:
        margin = float((ebitda / rev * 100).quantize(Decimal("0.01")))
        margin_status = "DEFINED"
    return {
        "revenue": s(rev),
        "cogs": s(g("cogs")),
        "personnel": s(g("personnel")),
        "other_opex": s(g("other_opex")),
        "depreciation": s(g("depreciation")),
        "gross_profit": s(add("revenue", "cogs")),
        "ebitda": s(ebitda),
        "ebit": s(add("revenue", "cogs", "personnel", "other_opex", "depreciation")),
        "ebitda_margin_pct": margin,
        "ebitda_margin_status": margin_status,
    }


def monthly(lines: Mapping[Key, Decimal], periods: list[str]) -> list[dict[str, Any]]:
    out = []
    for p in periods:
        vs = [v for (_c, _a, pp), v in lines.items() if pp == p]
        out.append(
            {
                "period": p,
                "label": month_label(p),
                "amount": s(sum(vs, ZERO)) if vs else None,
                "lines": len(vs),
            }
        )
    return out


def metric_value(by: Mapping[str, Decimal], metric_id: str) -> Decimal | None:
    lns = TARGET_METRICS.get(metric_id)
    if not lns or all(by.get(x) is None for x in lns):
        return None
    return sum((by.get(x) or ZERO for x in lns), ZERO)


def gap_row(
    metric_id: str, target: Decimal | None, bottom: Decimal | None, materiality_pct: Any
) -> dict[str, Any]:
    """§5.3: gap = bottom-up − target; gap % on |target|; a missing side keeps the gap None (never a zero gap)."""
    gap = gap_pct = None
    if target is None and bottom is None:
        status = "NOT_COMPARABLE"
    elif target is None:
        status = "NO_TARGET"
    elif bottom is None:
        status = "NO_SUBMISSION"
    else:
        gap = bottom - target
        gap_pct = (
            None
            if target == 0
            else float((gap / abs(target) * 100).quantize(Decimal("0.01")))
        )
        tol = abs(target) * Decimal(str(materiality_pct)) / 100
        status = "ON_TARGET" if abs(gap) <= tol else ("BELOW" if gap < 0 else "ABOVE")
    return {
        "metric_id": metric_id,
        "label": TARGET_LABELS.get(metric_id, metric_id),
        "target": s(target),
        "bottom_up": s(bottom),
        "gap": s(gap),
        "gap_pct": gap_pct,
        "status": status,
        "favourable": None if gap is None else gap >= 0,
    }


def engine_cross_check(rows: list[dict[str, Any]]) -> bool:
    """The existing engine's ``reconcile_targets`` on the same rows gives the same gaps (one arithmetic, two callers)."""
    tg = [
        {"bu_id": r["bu_id"], "line": r["metric_id"], "amount": r["target"]}
        for r in rows
        if r["target"] is not None
    ]
    ln = [
        {
            "bu_id": r["bu_id"],
            "line": r["metric_id"],
            "period": "FY",
            "amount": r["bottom_up"],
        }
        for r in rows
        if r["bottom_up"] is not None
    ]
    if not tg and not ln:
        return True
    rec = engine_budget.reconcile_targets(tg, ln)
    by = {(x["bu_id"], x["line"]): x for x in rec["rows"]}
    for r in rows:
        e = by.get((r["bu_id"], r["metric_id"]))
        if e is None:
            if r["target"] is not None or r["bottom_up"] is not None:
                return False
            continue
        mine = None if r["gap"] is None else Decimal(r["gap"])
        theirs = None if e["gap"] is None else Decimal(str(e["gap"])).quantize(CENT)
        if mine != theirs:
            return False
    return True


# ----------------------------------------------------------------------------------------------- validation


def _c(
    cid: str, title: str, ok: bool | None, detail: str, hard: bool = True
) -> dict[str, Any]:
    return {
        "id": cid,
        "title": title,
        "severity": "HARD" if hard else "ADVISORY",
        "outcome": "NOT_APPLICABLE" if ok is None else ("PASS" if ok else "FAIL"),
        "detail": detail,
    }


def validate(
    lines: Mapping[Key, Decimal],
    unit: Mapping[str, Any],
    accounts: Mapping[str, Mapping[str, Any]],
    periods: list[str],
    targets: Mapping[str, Decimal | None],
    materiality_pct: Any,
) -> list[dict[str, Any]]:
    """BD-09 / §5.4: the deterministic receipts of one unit's draft (hard checks block submission)."""
    out = []
    out.append(
        _c(
            "BV-H01",
            "Lines entered",
            bool(lines),
            f"{len(lines)} month values on the unit's lines."
            if lines
            else "No budget line is entered yet.",
        )
    )
    combos: dict[tuple[str, str], set[str]] = {}
    for cc, acct, p in lines:
        combos.setdefault((cc, acct), set()).add(p)
    gaps = [
        (k, [p for p in periods if p not in ps])
        for k, ps in sorted(combos.items())
        if len(ps) != len(periods)
    ]
    out.append(
        _c(
            "BV-H02",
            "All twelve months on every line",
            not gaps,
            "Every line has a value for each month Jan–Dec (an explicit zero counts; a missing month is not zero)."
            if not gaps
            else f"{len(gaps)} line(s) miss months, e.g. {unit['cc_names'].get(gaps[0][0][0], 'a cost centre')} · "
            f"{(accounts.get(gaps[0][0][1]) or {}).get('account_name', 'an account')}: "
            + ", ".join(month_label(p) for p in gaps[0][1][:4])
            + ("…" if len(gaps[0][1]) > 4 else ""),
        )
    )
    bad_cc = sorted({cc for cc, _a, _p in lines if cc not in unit["cost_center_ids"]})
    bad_acct = sorted({a for _c2, a, _p in lines if line_of(accounts.get(a)) is None})
    out.append(
        _c(
            "BV-H03",
            "Cost centres and accounts belong to the unit",
            not bad_cc and not bad_acct,
            "Every line is on one of the unit's cost centres and a budgetable P&L account."
            if not (bad_cc or bad_acct)
            else "Lines outside the unit's master data: "
            + ", ".join(bad_cc + bad_acct),
        )
    )
    bad_sign = [
        k
        for k, v in lines.items()
        if (line_of(accounts.get(k[1])) in REVENUE_LINES and v < 0)
        or (line_of(accounts.get(k[1])) in COST_LINES and v > 0)
    ]
    out.append(
        _c(
            "BV-H04",
            "Signed by effect on profit",
            not bad_sign,
            "Revenue is positive and costs are negative."
            if not bad_sign
            else f"{len(bad_sign)} value(s) carry the wrong sign.",
        )
    )
    out_of_year = sorted({p for _c2, _a, p in lines if p not in periods})
    out.append(
        _c(
            "BV-H05",
            "Budget months only (no closed or bridge month)",
            not out_of_year,
            "Every value is in Jan–Dec of the fiscal year."
            if not out_of_year
            else "Outside the year: " + ", ".join(out_of_year),
        )
    )
    by = by_line(lines, accounts)
    has_rev = by.get("revenue") is not None
    out.append(
        _c(
            "BV-H06",
            "Revenue or cost budget present",
            bool(by),
            "The unit budgets "
            + ", ".join(LINE_LABELS[ln] for ln in LINE_LABELS if ln in by)
            + "."
            if by
            else "No revenue or cost is budgeted.",
        )
    )
    for mid in TARGET_METRICS:
        t = targets.get(mid)
        b = metric_value(by, mid)
        g = gap_row(mid, t, b, materiality_pct)
        lbl = TARGET_LABELS[mid]
        out.append(
            _c(
                f"BV-A-{mid}",
                f"{lbl} against the approved target",
                None
                if g["status"] in ("NOT_COMPARABLE", "NO_TARGET", "NO_SUBMISSION")
                else g["status"] == "ON_TARGET",
                (
                    f"{lbl}: no approved target for this unit."
                    if t is None
                    else f"{lbl}: nothing budgeted yet."
                    if b is None
                    else f"{lbl} is {g['gap_pct']}% {'above' if (g['gap'] or '0')[0] != '-' else 'below'} the approved "
                    f"target (materiality {materiality_pct}%): the gap is shown at G2, never hidden."
                    if g["status"] != "ON_TARGET"
                    else f"{lbl} is within {materiality_pct}% of the approved target."
                ),
                hard=False,
            )
        )
    out.append(
        _c(
            "BV-A-REVENUE",
            "Revenue budgeted",
            None if not lines else has_rev,
            "Revenue is budgeted."
            if has_rev
            else "No revenue is budgeted (fine for a cost centre unit such as Corporate).",
            hard=False,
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
        "ready": not failed,
    }


# ----------------------------------------------------------------------------------------------- G2 manifest


def manifest(
    cycle: Mapping[str, Any], states: list[dict[str, Any]], policy_hash: str
) -> dict[str, Any]:
    """The SubmissionCompletionManifest (§6.3): expected = accepted ∪ waived, disjoint, every unit once; an empty
    expected set is blocked (§3.4). The server recomputes it at every gate — never trusts a client copy."""
    expected = sorted(cycle["content"]["scope"]["bu_ids"])
    accepted = [
        {
            "bu_id": x["bu_id"],
            "submission_id": x["submission_id"],
            "submission_revision_id": x["revision_id"],
            "revision_no": x["revision_no"],
            "submission_hash": x["content_hash"],
            "line_set_hash": x["line_set_hash"],
            "submitted_by": x["submitted_by"],
            "review_id": x["review_id"],
            "reviewed_by": x["reviewed_by"],
        }
        for x in states
        if x["status"] == "ACCEPTED"
    ]
    waived = [
        {
            "bu_id": x["bu_id"],
            "exception_id": x["exception"]["id"],
            "reason_code": x["exception"]["reason_code"],
            "decision_id": x["exception"]["decision_id"],
            "decided_by": x["exception"]["decided_by"],
            "review_by": x["exception"]["review_by"],
            "treatment": "excluded_from_submitted_total",
            "exposure": x["exception"]["exposure"],
        }
        for x in states
        if x["status"] == "WAIVED_WITH_AUTHORIZED_EXCEPTION"
    ]
    a_ids = [a["bu_id"] for a in accepted]
    w_ids = [w["bu_id"] for w in waived]
    covered = set(a_ids) | set(w_ids)
    unresolved = [b for b in expected if b not in covered]
    problems = []
    if not expected:
        problems.append(
            "No business unit is expected: an annual budget needs at least one."
        )
    if (
        set(a_ids) & set(w_ids)
        or len(a_ids) != len(set(a_ids))
        or len(w_ids) != len(set(w_ids))
    ):
        problems.append("A business unit is both accepted and waived, or listed twice.")
    extra = sorted(covered - set(expected))
    if extra:
        problems.append("Units outside the approved target scope: " + ", ".join(extra))
    if unresolved:
        problems.append(f"{len(unresolved)} unit(s) neither accepted nor waived.")
    body = {
        "schema_version": "ff.budget.g2_completion.v1",
        "tenant_id": cycle["tenant_id"],
        "cycle_id": cycle["id"],
        "process_id": cycle["process_id"],
        "fiscal_year": cycle["fiscal_year"],
        "target_set_revision_id": cycle["target_revision_id"],
        "target_set_revision_hash": cycle["target_hash"],
        "cycle_hash": cycle["content_hash"],
        "policy_hash": policy_hash,
        "expected_bu_ids": expected,
        "accepted": sorted(accepted, key=lambda a: a["bu_id"]),
        "waived": sorted(waived, key=lambda w: w["bu_id"]),
        "unresolved_bu_ids": unresolved,
        "status": "READY_FOR_G2" if not problems else "BLOCKED_INCOMPLETE",
        "problems": problems,
    }
    return {**body, "candidate_hash": chash(body)}


# ----------------------------------------------------------------------------------------------- G3 candidate


def candidate_tieouts(
    accepted: list[dict[str, Any]],
    accounts: Mapping[str, Mapping[str, Any]],
    hierarchy: Mapping[str, Any],
    periods: list[str],
) -> dict[str, Any]:
    """§5.7 / §8.4: the candidate's leaf lines rolled account → BU → entity → group, each level recomputed from the
    leaves and compared to the cent; unique leaf grain (a unit's lines are its own leaves: no parent and child both
    counted); full FY calendar; no plug. ``accepted``: [{bu_id, entity_id, lines: {Key: Decimal}}]."""
    leaf: dict[tuple[str, str, str, str, str], Decimal] = {}
    dup = 0
    wrong_unit = 0
    for a in accepted:
        ccs = {
            c
            for c, v in hierarchy["cost_centers"].items()
            if v.get("bu_id") == a["bu_id"]
        }
        for (cc, acct, p), v in a["lines"].items():
            if cc not in ccs:
                wrong_unit += 1
            k = (a["entity_id"], a["bu_id"], cc, acct, p)
            if k in leaf:
                dup += 1
            leaf[k] = v
    by_acct: dict[str, Decimal] = {}
    by_bu: dict[str, Decimal] = {}
    by_ent: dict[str, Decimal] = {}
    by_month: dict[str, Decimal] = {}
    for (e, b, _cc, acct, p), v in leaf.items():
        by_acct[acct] = by_acct.get(acct, ZERO) + v
        by_bu[b] = by_bu.get(b, ZERO) + v
        by_ent[e] = by_ent.get(e, ZERO) + v
        by_month[p] = by_month.get(p, ZERO) + v
    group = sum(leaf.values(), ZERO)
    ties = {
        "accounts": sum(by_acct.values(), ZERO) == group,
        "business_units": sum(by_bu.values(), ZERO) == group,
        "entities": sum(by_ent.values(), ZERO) == group,
        "months": sum(by_month.values(), ZERO) == group,
    }
    # each unit's submitted total equals its share of the candidate (nothing dropped or added on the way)
    unit_ties = all(
        sum(a["lines"].values(), ZERO) == by_bu.get(a["bu_id"], ZERO)
        for a in accepted
        if a["lines"]
    )
    months_missing = (
        [p for p in periods if p not in by_month] if leaf else list(periods)
    )
    lines_by: dict[str, Decimal] = {}
    for (_e, _b, _cc, acct, _p), v in leaf.items():
        ln = line_of(accounts.get(acct)) or "unmapped"
        lines_by[ln] = lines_by.get(ln, ZERO) + v
    month_pl = []
    for p in periods:
        mb: dict[str, Decimal] = {}
        for (_e, _b, _cc, acct, pp), v in leaf.items():
            if pp == p:
                ln = line_of(accounts.get(acct)) or "unmapped"
                mb[ln] = mb.get(ln, ZERO) + v
        month_pl.append({"period": p, "label": month_label(p), **pl(mb)})
    return {
        "leaf_count": len(leaf),
        "duplicate_leaves": dup,
        "lines_outside_unit": wrong_unit,
        "ties": ties,
        "unit_ties": unit_ties,
        "group_total": s(group),
        "by_entity": {k: s(v) for k, v in sorted(by_ent.items())},
        "by_business_unit": {k: s(v) for k, v in sorted(by_bu.items())},
        "by_account": {k: s(v) for k, v in sorted(by_acct.items())},
        "months_missing": months_missing,
        "pl": pl(lines_by),
        "monthly_pl": month_pl,
    }
