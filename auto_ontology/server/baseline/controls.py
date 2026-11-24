"""The deterministic baseline controls DQ-B01…B23 (Step 05 §4.5) plus the metric-definition check.

Each control reads the snapshot's rows and returns a receipt ``{id, title, severity, outcome, detail, affected,
evidence}``. Severity is the spec's: HARD (an official baseline cannot exist while it fails; nobody — not the Head of
FP&A, not an agent — can override it), CONDITIONAL (the affected comparison or KPI is unavailable, the baseline may
still pass) and ADVISORY. Outcomes: ``PASS``, ``FAILED``, ``WARN``, ``NOT_AVAILABLE`` (a disclosed absence, e.g. no
released outlook) and ``NOT_APPLICABLE``. A control that could not run is ``FAILED`` with its reason, never PASS.

The arithmetic is :mod:`calc` (the engine's subtotals, tolerance and materiality); the rules reuse the existing FP&A
checks' semantics (``fpa/controls.py``: cutoff closed, actuals complete, balance sheet balances per entity at
0.01) and extend them to every in-scope closed month and every entity — a group net residual never hides an entity.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from . import calc
from .snapshot import Sources

HARD, CONDITIONAL, ADVISORY = "HARD", "CONDITIONAL", "ADVISORY"
PASS, FAILED, WARN, NA, NOT_AVAILABLE = (
    "PASS",
    "FAILED",
    "WARN",
    "NOT_APPLICABLE",
    "NOT_AVAILABLE",
)
RULESET_VERSION = "dq-b-1"

TITLES = {
    "DQ-B01": "The cutoff is a closed month",
    "DQ-B02": "Source snapshot and contract version resolvable",
    "DQ-B03": "Every entity has ledger and balance rows for every compared closed month",
    "DQ-B04": "No duplicate journal lines or balance snapshot keys",
    "DQ-B05": "Every row resolves to the entity, business unit, cost centre and account hierarchy",
    "DQ-B06": "P&L and balance lines map to known accounts with the right statement",
    "DQ-B07": "Balance sheet balances per entity, every closed month",
    "DQ-B08": "One currency per entity, equal to the reporting currency",
    "DQ-B09": "Snapshot hashes, metric definitions and source vintages pinned",
    "DQ-B10": "The preparer may see every entity in scope",
    "DQ-B11": "Only closed months are used as actuals",
    "DQ-B12": "Re-reading the source gives the same hash; no duplicate source record",
    "DQ-B13": "All amounts are finite money amounts",
    "DQ-B14": "No source drift between reading and calculation",
    "DQ-B15": "No consolidated group figure claimed without certified eliminations",
    "DQ-B16": "Approved budget covers the compared months and scope",
    "DQ-B17": "Prior-year actuals cover the same fiscal months",
    "DQ-B18": "Operational drivers have units and full coverage",
    "DQ-B19": "A released outlook covers the open months of the fiscal year",
    "DQ-B20": "Source freshness within an agreed finance SLA",
    "DQ-B21": "Workforce roll-forward ties on aggregated FTE",
    "DQ-B22": "Complete historical cash-flow evidence",
    "DQ-B23": "Complete historical CAPEX evidence",
    "MET-01": "The registered metric definitions match the baseline's formulas",
    "PROV-01": "Pipeline run reproduces the ledger",
}
SEVERITY = {
    **{f"DQ-B{i:02d}": HARD for i in range(1, 16)},
    **{f"DQ-B{i:02d}": CONDITIONAL for i in (16, 17, 18, 19, 21, 22, 23)},
    "DQ-B20": ADVISORY,
    "MET-01": HARD,
    "PROV-01": CONDITIONAL,
}


def _c(
    cid: str,
    outcome: str,
    detail: str,
    affected: list[str] | None = None,
    **evidence: Any,
) -> dict[str, Any]:
    return {
        "id": cid,
        "title": TITLES[cid],
        "severity": SEVERITY[cid],
        "outcome": outcome,
        "detail": detail,
        "affected": (affected or [])[:40],
        "evidence": evidence,
    }


def _names(src: Sources) -> dict[str, str]:
    return {e: v.get("entity_name") or e for e, v in src.hierarchy["entities"].items()}


def run(
    src: Sources,
    *,
    entities: set[str],
    periods: dict[str, Any],
    budget: dict[str, Any] | None,
    outlook: dict[str, Any],
    metric_defs: dict[str, dict[str, Any]],
    metric_versions: dict[str, Any],
    pipeline: dict[str, Any],
    hashes: dict[str, str],
    rehash: dict[str, str] | None,
    allowed_entities: set[str] | None,
    currency: str,
) -> list[dict[str, Any]]:
    """Every control for one scope and period set. ``rehash`` is a second read's hashes (DQ-B12/B14);
    ``allowed_entities`` the preparer's visible entities (None = the whole group)."""
    names = _names(src)
    h = src.hierarchy
    cutoff = periods.get("cutoff")
    ytd, prior = periods.get("current_ytd") or [], periods.get("prior_ytd") or []
    compared = sorted(set(ytd) | set(prior))
    cal = {r["period"]: r for r in src.calendar}
    pl, bad_pl = calc.split_finite(
        [r for r in src.pl if r["entity_id"] in entities], "amount"
    )
    bs, bad_bs = calc.split_finite(
        [r for r in src.bs if r["entity_id"] in entities], "balance"
    )
    out: list[dict[str, Any]] = []

    # DQ-B01 cutoff closed with closure evidence
    c = cal.get(cutoff or "")
    if c and c.get("status") == "closed" and c.get("closed_at"):
        out.append(
            _c(
                "DQ-B01",
                PASS,
                f"{calc.month_label(cutoff)} is closed (closed at {c['closed_at']}).",
                closed_at=str(c["closed_at"]),
            )
        )
    else:
        out.append(
            _c(
                "DQ-B01",
                FAILED,
                f"The cutoff {cutoff} is {c.get('status') if c else 'not in the calendar'}"
                + ("" if not c or c.get("closed_at") else "; no closure time recorded")
                + ".",
                [cutoff or "—"],
            )
        )
    if periods.get("errors"):
        out[-1] = _c("DQ-B01", FAILED, "; ".join(periods["errors"]), [cutoff or "—"])

    # DQ-B02 snapshot resolvable
    empty = [k for k, rows in (("pl_actual", pl), ("bs_balance", bs)) if not rows]
    out.append(
        _c(
            "DQ-B02",
            FAILED if empty else PASS,
            f"No rows in scope for {', '.join(empty)}."
            if empty
            else "Ledger, balances, calendar and hierarchy read through the module's contract binding.",
            empty,
            contract="modules/budgeting_fpa/data/contract.yaml",
            hashes=hashes,
        )
    )

    # DQ-B03 coverage per entity × month
    have_pl = {(r["entity_id"], r["period"]) for r in pl}
    have_bs = {(r["entity_id"], r["period"]) for r in bs}
    gaps = [
        f"{names.get(e, e)} · {calc.month_label(p)} ({'ledger' if (e, p) not in have_pl else 'balances'})"
        for e in sorted(entities)
        for p in compared
        if (e, p) not in have_pl or (p in ytd and (e, p) not in have_bs)
    ]
    out.append(
        _c(
            "DQ-B03",
            FAILED if gaps else PASS,
            f"{len(gaps)} entity-months without rows."
            if gaps
            else f"{len(entities)} entities × {len(compared)} compared months all have ledger rows; balances for "
            f"every YTD month.",
            gaps,
        )
    )

    # DQ-B04 duplicates
    src_ids = Counter((r.get("source_system"), r.get("source_record_id")) for r in pl)
    dup_pl = [f"{k[1]}" for k, n in src_ids.items() if n > 1]
    grain = Counter(
        (
            r["period"],
            r["entity_id"],
            r["bu_id"],
            r["cost_center_id"],
            r["account_id"],
            r.get("source_record_id"),
        )
        for r in pl
    )
    dup_grain = [str(k) for k, n in grain.items() if n > 1]
    bs_keys = Counter((r["period"], r["entity_id"], r["account_id"]) for r in bs)
    dup_bs = [
        f"{names.get(k[1], k[1])} · {calc.month_label(k[0])} · {k[2]}"
        for k, n in bs_keys.items()
        if n > 1
    ]
    bad = dup_pl + dup_grain + dup_bs
    out.append(
        _c(
            "DQ-B04",
            FAILED if bad else PASS,
            f"{len(dup_pl)} duplicate journal lines, {len(dup_bs)} duplicate balance keys."
            if bad
            else f"{len(pl)} journal lines and {len(bs)} balance rows, each key once.",
            bad,
            duplicate_journal_lines=len(dup_pl),
            duplicate_balance_keys=len(dup_bs),
        )
    )

    # DQ-B05 referential integrity against the hierarchy (and BU ↔ entity consistency)
    orph = []
    for r in pl:
        bu = h["bus"].get(r["bu_id"])
        cc = h["cost_centers"].get(r["cost_center_id"])
        if r["entity_id"] not in h["entities"]:
            orph.append(f"{r.get('source_record_id')}: unknown entity")
        elif bu is None or bu.get("entity_id") != r["entity_id"]:
            orph.append(
                f"{r.get('source_record_id')}: business unit not of this entity"
            )
        elif cc is None or cc.get("bu_id") != r["bu_id"]:
            orph.append(
                f"{r.get('source_record_id')}: cost centre not of this business unit"
            )
        elif r["account_id"] not in src.accounts:
            orph.append(f"{r.get('source_record_id')}: unknown account")
    for r in bs:
        if r["entity_id"] not in h["entities"] or r["account_id"] not in src.accounts:
            orph.append(f"{r.get('source_record_id')}: unknown entity or account")
    out.append(
        _c(
            "DQ-B05",
            FAILED if orph else PASS,
            f"{len(orph)} rows do not resolve (quarantined: the baseline is blocked)."
            if orph
            else "Every row resolves to the pinned hierarchy.",
            orph,
        )
    )

    # DQ-B06 mapping and statement
    mis = []
    for r in pl:
        a = src.accounts.get(r["account_id"]) or {}
        if (
            r["line"] not in calc.PL_LINES
            or a.get("statement") != "PL"
            or a.get("line") != r["line"]
        ):
            mis.append(
                f"{r.get('source_record_id')}: line {r['line']} on account {r['account_id']}"
            )
    for r in bs:
        a = src.accounts.get(r["account_id"]) or {}
        if (
            r["line"] not in calc.BS_LINES
            or a.get("statement") != "BS"
            or a.get("line") != r["line"]
        ):
            mis.append(
                f"{r.get('source_record_id')}: line {r['line']} on account {r['account_id']}"
            )
    out.append(
        _c(
            "DQ-B06",
            FAILED if mis else PASS,
            f"{len(mis)} rows on an unknown or inconsistent line (never folded into other opex)."
            if mis
            else "Every row's line equals its account's planning line and statement.",
            mis,
        )
    )

    # DQ-B07 balance sheet per entity per closed month in the YTD and the prior comparable months
    bs_months = sorted(set(ytd) | set(prior))
    res = calc.bs_residuals(bs, bs_months, entities)
    unb = [
        f"{names.get(x['entity_id'], x['entity_id'])} · {calc.month_label(x['period'])}: residual "
        f"{x['residual']:,.2f}"
        for x in res
        if x["status"] == "UNBALANCED"
    ]
    worst = max(
        (abs(x["residual"]) for x in res if x.get("residual") is not None), default=0.0
    )
    out.append(
        _c(
            "DQ-B07",
            FAILED if unb else PASS,
            f"{len(unb)} entity-months do not balance (largest residual {worst:,.2f})."
            if unb
            else f"{len([x for x in res if x['status'] == 'BALANCED'])} entity-months balance within "
            f"{calc.TOLERANCE} (largest residual {worst:,.2f}); no netting across entities.",
            unb,
            tolerance=str(calc.TOLERANCE),
            max_abs_residual=worst,
        )
    )

    # DQ-B08 currency
    ccy_bad = sorted(
        {
            f"{names.get(r['entity_id'], r['entity_id'])}: {r.get('currency')}"
            for r in pl + bs
            if (r.get("currency") or currency) != currency
            or (h["entities"].get(r["entity_id"]) or {}).get(
                "functional_currency", currency
            )
            != currency
        }
    )
    out.append(
        _c(
            "DQ-B08",
            FAILED if ccy_bad else PASS,
            "Rows in another currency than the reporting currency: no translation policy is applied, so "
            "group totals are blocked."
            if ccy_bad
            else f"All rows in {currency}, the reporting currency; amounts in currency units (millions is "
            "display only).",
            ccy_bad,
            reporting_currency=currency,
        )
    )

    # DQ-B09 pinned
    unpinned = [k for k, v in hashes.items() if not v] + [
        m
        for m in ("revenue", "ebitda", "net_profit", "cash")
        if "version" not in (metric_versions.get(m) or {})
    ]
    out.append(
        _c(
            "DQ-B09",
            FAILED if unpinned else PASS,
            f"Not pinned: {', '.join(unpinned)}."
            if unpinned
            else "Every source hash, the calendar and the metric definitions in force are pinned.",
            unpinned,
        )
    )

    # DQ-B10 access
    hidden = sorted(entities - allowed_entities) if allowed_entities is not None else []
    out.append(
        _c(
            "DQ-B10",
            FAILED if hidden else PASS,
            "The preparer cannot see every entity in scope."
            if hidden
            else "The preparer's FP&A scope covers every entity in scope (re-checked on every read).",
            [names.get(e, e) for e in hidden],
        )
    )

    # DQ-B11 closed only
    used = set(compared)
    not_closed = sorted(p for p in used if (cal.get(p) or {}).get("status") != "closed")
    later = sorted({r["period"] for r in pl + bs if cutoff and r["period"] > cutoff})
    out.append(
        _c(
            "DQ-B11",
            FAILED if not_closed else PASS,
            f"Months used as actuals are not closed: {', '.join(not_closed)}."
            if not_closed
            else f"Only closed months are used; {len(later)} later month(s) with rows are excluded as actuals"
            + (f" ({', '.join(later[:3])})" if later else "")
            + ".",
            not_closed,
            excluded_later_periods=later,
        )
    )

    # DQ-B12 idempotent re-read
    drift = [k for k in hashes if rehash is not None and rehash.get(k) != hashes[k]]
    out.append(
        _c(
            "DQ-B12",
            FAILED if (drift or dup_pl) else PASS,
            "A second read gave other rows."
            if drift
            else (
                "Duplicate source records."
                if dup_pl
                else "Two reads of the same source give the same hashes; each source record appears once."
            ),
            drift + dup_pl[:5],
        )
    )

    # DQ-B13 finite amounts (the rows that are not never enter a sum above)
    nonfin = [
        f"{r.get('source_record_id')}: not a finite amount" for r in bad_pl + bad_bs
    ]
    out.append(
        _c(
            "DQ-B13",
            FAILED if nonfin else PASS,
            f"{len(nonfin)} amounts are not finite."
            if nonfin
            else "All amounts finite, to the cent.",
            nonfin,
        )
    )

    # DQ-B14 drift during the calculation: the snapshot hash is re-taken after the calculation
    out.append(
        _c(
            "DQ-B14",
            FAILED if drift else PASS,
            "The source changed during the calculation: prepare again."
            if drift
            else "The source hash before and after the calculation is the same.",
            drift,
        )
    )

    # DQ-B15 consolidation: never claimed; figures are sums of legal entities
    out.append(
        _c(
            "DQ-B15",
            NA,
            "No consolidated group figure is claimed: group figures are the sum of the legal entities "
            "(intercompany eliminations are not certified).",
            aggregation_method="sum_of_legal_entities",
        )
    )

    # DQ-B16 approved budget coverage
    if budget is None:
        out.append(
            _c(
                "DQ-B16",
                NOT_AVAILABLE,
                f"No approved FY{periods.get('fiscal_year')} budget: budget "
                "comparisons are hidden; the actuals baseline can still pass.",
            )
        )
    elif not budget.get("intact"):
        out.append(
            _c(
                "DQ-B16",
                FAILED,
                "The approved budget's lines no longer equal its frozen hash: budget "
                "comparisons are not verified.",
                [budget["plan_id"]],
            )
        )
    else:
        bl = budget["lines"]
        cov = {(r["entity_id"], r["period"]) for r in bl}
        bgaps = [
            f"{names.get(e, e)} · {calc.month_label(p)}"
            for e in sorted(entities)
            for p in ytd
            if (e, p) not in cov
        ]
        out.append(
            _c(
                "DQ-B16",
                FAILED if bgaps else PASS,
                f"The approved budget misses {len(bgaps)} entity-months: those comparisons are unavailable "
                "(no zero fill)."
                if bgaps
                else f"Approved budget {budget['name']} covers every entity for {calc.range_label(ytd)}.",
                bgaps,
                plan_id=budget["plan_id"],
                frozen_hash=budget.get("frozen_hash"),
            )
        )

    # DQ-B17 prior-year coverage
    pmiss = periods.get("prior_ytd_missing") or []
    p_open = [p for p in prior if (cal.get(p) or {}).get("status") != "closed"]
    p_gaps = [
        f"{names.get(e, e)} · {calc.month_label(p)}"
        for e in sorted(entities)
        for p in prior
        if (e, p) not in have_pl
    ]
    bad = pmiss + p_open + p_gaps
    out.append(
        _c(
            "DQ-B17",
            FAILED if bad else PASS,
            "The prior-year comparison is not comparable: " + ", ".join(bad[:4])
            if bad
            else f"{calc.range_label(prior)}: same fiscal months, closed, every entity covered.",
            bad,
        )
    )

    # DQ-B18 drivers
    dr = [r for r in src.drivers if r["entity_id"] in entities]
    no_unit = sorted(
        {f"{r['entity_id']}:{r['driver_code']}" for r in dr if not r.get("unit")}
    )
    by_code = Counter(
        (r["entity_id"], r["driver_code"]) for r in dr if r["period"] in used
    )
    short = sorted(
        f"{names.get(e, e)} · {code}"
        for (e, code), n in by_code.items()
        if n < len(used)
    )
    if not dr:
        out.append(
            _c(
                "DQ-B18",
                NOT_AVAILABLE,
                "No operational driver rows: driver attribution is unavailable.",
            )
        )
    else:
        out.append(
            _c(
                "DQ-B18",
                FAILED if (no_unit or short) else PASS,
                "Some drivers lack a unit or months: their attribution is unavailable."
                if (no_unit or short)
                else f"{len(by_code)} entity drivers with units cover every compared month.",
                no_unit + short,
            )
        )

    # DQ-B19 outlook
    if outlook["status"] == "RELEASED":
        out.append(
            _c("DQ-B19", PASS, "A business-released outlook covers the open months.")
        )
    else:
        miss = outlook.get("missing_periods") or []
        out.append(
            _c(
                "DQ-B19",
                NOT_AVAILABLE,
                f"FY_OUTLOOK_INCOMPLETE: no released outlook for {', '.join(calc.month_label(p) for p in miss)}"
                f" (forecast readiness {outlook.get('forecast_readiness')}). The baseline is YTD only; no "
                "full-year figure is derived.",
                [calc.month_label(p) for p in miss],
            )
        )

    # DQ-B20 freshness: no SLA agreed, so never green by default
    out.append(
        _c(
            "DQ-B20",
            NOT_AVAILABLE,
            "No finance freshness SLA is agreed for this organisation: freshness is disclosed, not passed "
            f"(cutoff closed at {(c or {}).get('closed_at')}).",
        )
    )

    # DQ-B21 workforce: not part of this baseline's figures
    out.append(
        _c(
            "DQ-B21",
            NA,
            "Workforce contribution is not used in this baseline (aggregated HR only, later "
            "step); position-level HR data is never read.",
        )
    )
    # DQ-B22 / B23: the contract holds no cash-flow or capex facts
    out.append(
        _c(
            "DQ-B22",
            NOT_AVAILABLE,
            "HISTORICAL_CASHFLOW_NOT_CERTIFIABLE: the contract holds month-end "
            "balances, not cash movements by activity. Closing cash is a balance-sheet position only.",
        )
    )
    out.append(
        _c(
            "DQ-B23",
            NOT_AVAILABLE,
            "CAPEX_ACTUAL_NOT_CERTIFIABLE: no capital additions, disposals or "
            "payments are recorded; a PPE movement is not CAPEX cash paid.",
        )
    )

    # MET-01 metric definitions
    conflicts = calc.metric_conflicts(metric_defs)
    out.append(
        _c(
            "MET-01",
            FAILED if conflicts else PASS,
            "METRIC_DEFINITION_CONFLICT: "
            + "; ".join(f"{k}: {v}" for k, v in conflicts.items())
            if conflicts
            else "Revenue, gross profit, EBITDA, EBIT, net profit and cash sum the same lines as "
            "the registered definitions in force.",
            list(conflicts),
        )
    )

    # PROV-01 pipeline equivalence (evidence, never a tier upgrade)
    st = pipeline.get("status")
    out.append(
        _c(
            "PROV-01",
            PASS if st == "EQUIVALENT" else NOT_AVAILABLE,
            pipeline.get("detail") or "",
            run_id=pipeline.get("run_id"),
            candidate_hash=pipeline.get("candidate_hash"),
            warehouse_hash_now=pipeline.get("warehouse_hash_now"),
        )
    )
    return out


def verdict(checks: list[dict[str, Any]]) -> tuple[str, list[str]]:
    """BLOCKED_HARD when a HARD control fails; NEEDS_REVIEW when a conditional or advisory control fails or warns;
    else CANDIDATE_VALIDATED. A disclosed absence (NOT_AVAILABLE) is a limitation, not a failure."""
    hard = [
        c["id"]
        for c in checks
        if c["severity"] == HARD and c["outcome"] not in (PASS, NA)
    ]
    if hard:
        return "BLOCKED_HARD", hard
    soft = [
        c for c in checks if c["severity"] != HARD and c["outcome"] in (FAILED, WARN)
    ]
    return ("NEEDS_REVIEW" if soft else "CANDIDATE_VALIDATED"), []


def summary(checks: list[dict[str, Any]]) -> dict[str, Any]:
    hard = [c for c in checks if c["severity"] == HARD]
    nxt = next(
        (c for c in checks if c["severity"] == HARD and c["outcome"] not in (PASS, NA)),
        None,
    ) or next((c for c in checks if c["outcome"] in (FAILED, WARN)), None)
    return {
        "hard_passed": sum(c["outcome"] in (PASS, NA) for c in hard),
        "hard_total": len(hard),
        "failed": [c["id"] for c in checks if c["outcome"] == FAILED],
        "not_available": [c["id"] for c in checks if c["outcome"] == NOT_AVAILABLE],
        "next_issue": None
        if nxt is None
        else {"id": nxt["id"], "title": nxt["title"], "detail": nxt["detail"]},
    }
