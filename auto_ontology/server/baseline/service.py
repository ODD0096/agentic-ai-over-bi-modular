"""The Financial Baseline service (Step 05 §4–§9; slices P0-B…P0-D, P0-G): prepare, read, check, certify, accept.

One package = one immutable answer to "what happened up to the cutoff, for this scope": closed actuals (FY YTD and the
same months a year earlier), the approved budget comparison where it exists, the EBITDA bridge, balance-sheet
positions at the cutoff, the deterministic controls and the evidence-first diagnostics — every figure computed here by
:mod:`calc` from the warehouse rows (no model, no widget formula), with the hashes of the rows it read.

Human acts, each by a named person with a reason, each re-checked on the exact content hash against the source as it
is *now* (a changed source is ``409 STALE_BASELINE``; a failed hard control has no approve route for anybody):

1. the preparer (FP&A analyst or Head; ``fpa:baseline:prepare``) prepares and submits it for certification — a Work
   task for a Financial Controller who did not prepare it;
2. the Financial Controller (``fpa:baseline:certify``) **certifies** the closed actuals of the package (accounting
   sign-off, the readiness gate R4-15 ``baseline_signoff``) or sends it back — then a Work task for a Head of FP&A;
3. the Head of FP&A (``fpa:baseline:accept``) **accepts it for targets** (a qualified ``YTD_ONLY`` reference while no
   outlook is released, acknowledged explicitly), sends it back or rejects it.

Certification (data) and acceptance (business) are separate statuses; neither approves a target or a budget. The
project's earlier accepted package reads SUPERSEDED for future use (never rewritten). Every write is one event in the
Work ledger (hash-chained), every decision also an append-only row with the exact content hash.
"""

from __future__ import annotations

import logging
import time
from decimal import Decimal
from typing import Any, Callable

import psycopg
from fastapi import HTTPException

from auto_ontology.server.fpa import data, settings
from auto_ontology.server.fpa import scope as sc

from . import calc, controls, diagnostics, flags, snapshot, store

log = logging.getLogger(__name__)

SCHEMA_VERSION = "1.0"
ORIGIN = "finance_baseline"
VALUE_CLASSES = {
    "ACTUAL_CLOSED": "Actual · closed",
    "PRIOR_YEAR_ACTUAL": "Prior-year actual",
    "BUDGET_APPROVED": "Approved budget",
    "FORECAST_OFFICIAL_RUN": "Official forecast run",
    "OUTLOOK_BUSINESS_RELEASED": "Released outlook",
    "FORECAST_EXPLORATORY": "Exploratory forecast",
    "SCENARIO_PREVIEW": "Scenario (simulation)",
    "MANAGEMENT_ASSUMPTION": "Management assumption",
    "DATA_MISSING": "Missing",
}
STATUS_LABELS = {
    "DRAFT": "Draft baseline · not accepted",
    "CHECKING": "Checking",
    "BLOCKED_HARD": "Financial reconciliation blocked",
    "NEEDS_REVIEW": "Needs review",
    "CANDIDATE_VALIDATED": "Candidate · controls passed",
    "IN_CERTIFICATION": "With the Financial Controller",
    "CERTIFIED": "Actuals certified · awaiting acceptance",
    "ACCEPTED_FOR_TARGETS": "Accepted for targets",
    "SUPERSEDED": "Superseded for future use",
    "SENT_BACK": "Sent back",
    "REJECTED": "Rejected",
}
CERTIFY_ROUTES = ("CERTIFY", "SEND_BACK")
ACCEPT_ROUTES = ("ACCEPT_FOR_TARGETS", "SEND_BACK", "REJECT")
_stale_memo: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}
_STALE_TTL = 20.0


def _err(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message, **extra})


def require_enabled() -> None:
    if not flags.enabled():
        raise _err(
            503,
            "NOT_ENABLED",
            "Financial baseline processing is switched off (FF_BASELINE_V1=0). The "
            "FP&A variance view stays available.",
        )


# ----------------------------------------------------------------------------------------------- access


def scope(tenant_id: str, user_id: str, perm: str = "fpa:read") -> sc.Scope:
    require_enabled()
    return sc.require(tenant_id, user_id, perm)


def allowed_entities(tenant_id: str, s: sc.Scope) -> set[str] | None:
    """None = the whole group. The baseline is per legal entity (the balance sheet ties per entity): a business-unit
    scope alone sees no baseline figure (never a widened or guessed split, BL-044)."""
    if s.all:
        return None
    ents = set(s.allowed_entities(data.hierarchy(tenant_id)))
    if not ents:
        raise _err(
            403,
            "SCOPE_GRANULARITY",
            "The financial baseline ties out per legal entity; your FP&A scope is "
            "business units only. Ask your administrator for an entity scope.",
        )
    return ents


def _visible_entities(tenant_id: str, s: sc.Scope) -> set[str]:
    h = data.hierarchy(tenant_id)
    a = allowed_entities(tenant_id, s)
    return set(h["entities"]) if a is None else a


def _project(
    tenant_id: str, user_id: str, project_id: str
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    from auto_ontology.server.projects import service as ps  # noqa: PLC0415

    return ps._visible(tenant_id, user_id, project_id)  # noqa: SLF001


def _workspace(tenant_id: str, project_id: str) -> dict[str, Any] | None:
    return store.q(
        "SELECT * FROM fpa_workspace WHERE tenant_id=%s AND project_id=%s ORDER BY created_at DESC "
        "LIMIT 1",
        (tenant_id, project_id),
        one=True,
    )


def _names(tenant_id: str) -> dict[str, str]:
    from auto_ontology.server.work import items  # noqa: PLC0415

    try:
        return {u: (p.get("name") or u) for u, p in items.people(tenant_id).items()}
    except Exception:  # noqa: BLE001 — a missing directory shows ids' owners as "a member", never an error
        return {}


def _ccy(tenant_id: str) -> str:
    return sc.tenant_of(tenant_id).reporting_currency


# ----------------------------------------------------------------------------------------------- idempotency


def _replay(
    tenant_id: str, key: str, op: str, request_hash: str
) -> dict[str, Any] | None:
    if not key or len(key) < 8 or len(key) > 120:
        raise _err(
            422,
            "IDEMPOTENCY_KEY_REQUIRED",
            "Give an idempotency_key of 8 to 120 characters.",
        )
    r = store.q(
        "SELECT * FROM fpa_baseline_request WHERE tenant_id=%s AND idempotency_key=%s",
        (tenant_id, key),
        one=True,
    )
    if not r:
        return None
    if r["operation"] != op or r["request_hash"] != request_hash:
        raise _err(
            409,
            "IDEMPOTENCY_KEY_REUSED",
            "This idempotency key was used for a different request: nothing "
            "was written.",
        )
    return {**r["response"], "replayed": True}


def _remember(
    cur: Any,
    tenant_id: str,
    key: str,
    op: str,
    request_hash: str,
    actor: str,
    response: dict[str, Any],
) -> None:
    cur.execute(
        "INSERT INTO fpa_baseline_request (tenant_id, idempotency_key, request_hash, operation, actor, "
        "response) VALUES (%s,%s,%s,%s,%s,%s)",
        (tenant_id, key, request_hash, op, actor, store.j(response)),
    )


def _once(
    tenant_id: str,
    key: str,
    op: str,
    request_hash: str,
    fn: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    hit = _replay(tenant_id, key, op, request_hash)
    if hit:
        return hit
    try:
        return fn()
    except psycopg.errors.UniqueViolation:
        hit = _replay(tenant_id, key, op, request_hash)
        if hit:
            return hit
        raise


# ----------------------------------------------------------------------------------------------- the calculation


def _materiality(tenant_id: str) -> tuple[float, float]:
    g = settings.model(tenant_id).general
    return g.materiality_pct, float(g.materiality_abs or 0.0)


def _kpi_rows(
    cur: dict[str, Decimal | None],
    prior: dict[str, Decimal | None],
    bud: dict[str, Decimal | None] | None,
    prior_fy: dict[str, Decimal | None] | None,
    periods: dict[str, Any],
    mv: dict[str, Any],
    outlook: dict[str, Any],
    budget_ref: str | None,
    conflicts: set[str],
) -> list[dict[str, Any]]:
    reg = {
        "revenue": "revenue",
        "cogs": "cost_of_sales",
        "gross_profit": "gross_profit",
        "personnel": "personnel_cost",
        "other_opex": "opex",
        "ebitda": "ebitda",
        "ebitda_margin_pct": "ebitda_margin",
        "depreciation": "depreciation",
        "ebit": "ebit",
        "net_profit": "net_profit",
    }
    blocked_by = {
        "revenue": "revenue",
        "gross_profit": "gross_profit",
        "ebitda": "ebitda",
        "ebitda_margin_pct": "ebitda",
        "ebit": "ebit",
        "net_profit": "net_profit",
        "operating_costs": "ebitda",
    }
    rows = []
    for key, meta in calc.KPI_META.items():
        conflict = blocked_by.get(key) in conflicts
        v = None if conflict else cur.get(key)
        d = meta["direction"]
        mid = reg.get(key)
        pct = meta["unit"] == "percent"
        fmt = (
            (lambda x: None if x is None else float(x.quantize(Decimal("0.01"))))
            if pct
            else calc.num
        )
        rows.append(
            {
                "kpi": key,
                "label": meta["label"],
                "unit": meta["unit"],
                "direction": d,
                "formula": meta["formula"],
                "metric_ref": mid,
                "metric_version": (mv.get(mid) or {}).get("version") if mid else None,
                "period_basis": "YTD_CLOSED",
                "value_class": "ACTUAL_CLOSED" if v is not None else "DATA_MISSING",
                "value_status": "METRIC_DEFINITION_CONFLICT"
                if conflict
                else ("CALCULATED" if v is not None else "DATA_MISSING"),
                "window_label": periods["labels"]["current_ytd"],
                "value": fmt(v),
                "prior_ytd": None if conflict else fmt(prior.get(key)),
                "budget_ytd": None if (conflict or bud is None) else fmt(bud.get(key)),
                "vs_prior": None
                if (conflict or pct)
                else calc.compare(v, prior.get(key), d),
                "vs_budget": None
                if (conflict or bud is None or pct)
                else calc.compare(v, bud.get(key), d),
                "budget_ref": budget_ref if bud is not None else None,
                "prior_fy": None
                if (conflict or prior_fy is None)
                else fmt(prior_fy.get(key)),
                "full_year": {
                    "status": "DATA_MISSING"
                    if outlook["status"] != "RELEASED"
                    else "NOT_COMBINED",
                    "missing_periods": outlook.get("missing_periods") or [],
                    "reason": "No released outlook for the open months: no full-year figure is formed.",
                },
            }
        )
    return rows


def compute(
    tenant_id: str,
    s: sc.Scope,
    *,
    project_id: str,
    cutoff: str | None,
    entities: set[str],
    target_fiscal_year: int | None,
    fresh: bool = False,
) -> dict[str, Any]:
    """The whole package content for one scope and cutoff (not stored). Deterministic for the same rows."""
    src = snapshot.read(tenant_id, fresh=fresh)
    co = src.company
    cut = cutoff or data.cutoff(tenant_id)
    if not calc.is_period(cut):
        raise _err(
            422, "CUT_OFF_NOT_CLOSED", "There is no closed month to use as the cutoff."
        )
    closed = [r["period"] for r in src.calendar if r.get("status") == "closed"]
    if cut not in closed:
        raise _err(
            422,
            "CUT_OFF_NOT_CLOSED",
            f"{calc.month_label(cut)} is not a closed month: only closed months "
            "are actuals.",
            closed_choices=closed[-12:][::-1],
        )
    periods = calc.fiscal_periods(
        src.calendar,
        cut,
        int(co.get("fiscal_year_start_month") or 1),
        target_fiscal_year,
    )
    used = (
        set(periods.get("current_ytd") or [])
        | set(periods.get("prior_ytd") or [])
        | set(periods.get("prior_fy") or [])
    )
    h = src.hierarchy
    allowed = (
        None if s.all else set(s.allowed_entities(h))
    )  # a revoked scope fails DQ-B10, never widens
    hashes = snapshot.hashes(src, entities, used)
    ccy = co.get("reporting_currency") or _ccy(tenant_id)
    fy = periods["fiscal_year"]
    budget = snapshot.approved_budget(tenant_id, fy)
    outlook = snapshot.outlook(tenant_id, periods["missing_outlook"])
    mv, mdefs = snapshot.metric_versions(tenant_id)
    pipe = snapshot.pipeline_evidence(tenant_id, src)
    prov = snapshot.provenance_of(tenant_id, pipe)
    conflicts = set(calc.metric_conflicts(mdefs))

    pl, _bad = calc.split_finite(
        [r for r in src.pl if r["entity_id"] in entities], "amount"
    )  # DQ-B13 reports
    bs_ok, _bad_bs = calc.split_finite(src.bs, "balance")
    src_bs = bs_ok
    ytd, prior = periods["current_ytd"], periods["prior_ytd"]
    cur_lines = calc.pl_lines(pl, ytd)
    prior_lines = calc.pl_lines(pl, prior)
    bud_rows = (
        [r for r in (budget or {}).get("lines", []) if r["entity_id"] in entities]
        if budget
        else []
    )
    budget_ok = bool(budget and budget.get("intact"))
    bud_lines = calc.pl_lines(bud_rows, ytd) if budget_ok else None
    cur_k = calc.kpis(cur_lines)
    prior_k = calc.kpis(prior_lines)
    bud_k = calc.kpis(bud_lines) if bud_lines is not None else None
    prior_fy_k = (
        calc.kpis(calc.pl_lines(pl, periods["prior_fy"]))
        if periods.get("prior_fy_complete")
        else None
    )
    kpi_rows = _kpi_rows(
        cur_k,
        prior_k,
        bud_k,
        prior_fy_k,
        periods,
        mv,
        outlook,
        (budget or {}).get("plan_id"),
        conflicts,
    )

    # positions at the cutoff (balance sheet: positions, not flows)
    pos = calc.bs_positions(src_bs, cut, entities)
    cash = pos.get("cash")
    nd = None
    if all(k in pos for k in ("debt", "facility", "cash")):
        nd = pos["debt"] + pos["facility"] - pos["cash"]
    positions = [
        {
            "kpi": "cash",
            "label": "Cash at cutoff",
            "unit": "currency",
            "direction": "higher_is_better",
            "value": calc.num(cash),
            "value_class": "ACTUAL_CLOSED" if cash is not None else "DATA_MISSING",
            "period_basis": "POSITION_AT_CUTOFF",
            "window_label": f"Position at {calc.month_label(cut)}",
            "metric_ref": "cash",
            "metric_version": (mv.get("cash") or {}).get("version"),
            "formula": "sum of cash balances (balance-sheet position, not a cash flow)",
            "prior": calc.num(
                calc.bs_positions(src_bs, calc._shift_month(cut, -12), entities).get(
                    "cash"
                )
            ),
        },  # noqa: SLF001
        {
            "kpi": "net_debt",
            "label": "Net debt at cutoff",
            "unit": "currency",
            "direction": "lower_is_better",
            "value": calc.num(nd),
            "value_class": "ACTUAL_CLOSED" if nd is not None else "DATA_MISSING",
            "period_basis": "POSITION_AT_CUTOFF",
            "window_label": f"Position at {calc.month_label(cut)}",
            "metric_ref": "net_debt",
            "metric_version": (mv.get("net_debt") or {}).get("version"),
            "formula": "term debt + facility drawn − cash (registered definition)",
            "prior": None,
        },
    ]
    unavailable = [
        {
            "kpi": "operating_cash_flow",
            "label": "Historical operating cash flow",
            "status": "NOT_CERTIFIABLE",
            "reason": "Source coverage insufficient: no cash movements by activity in the contract.",
        },
        {
            "kpi": "capex_paid",
            "label": "CAPEX cash paid",
            "status": "NOT_CERTIFIABLE",
            "reason": "Source coverage insufficient: a PPE movement is not CAPEX paid.",
        },
        {
            "kpi": "fy_full_year",
            "label": f"FY{fy} full year",
            "status": "DATA_MISSING",
            "reason": f"No approved year-end outlook for {', '.join(calc.month_label(p) for p in periods['missing_outlook'])}."
            if outlook["status"] != "RELEASED"
            else "Released outlook available (kept as its own value class).",
        },
    ]

    # monthly trend for the fiscal year: actual for closed months, budget only for the compared months
    fy_months = periods["fy_months"]
    trend: dict[str, Any] = {
        "periods": fy_months,
        "labels": [calc.month_label(p) for p in fy_months],
        "value_class": [
            ("ACTUAL_CLOSED" if p in ytd else "DATA_MISSING") for p in fy_months
        ],
    }
    for k in ("revenue", "ebitda"):
        act = calc.monthly(pl, ytd, None, k)
        pri = calc.monthly(pl, prior, None, k)
        bud = calc.monthly(bud_rows, ytd, None, k) if budget_ok else [None] * len(ytd)
        pad = [None] * (len(fy_months) - len(ytd))
        trend[k] = {
            "actual": [calc.num(v) for v in act] + pad,
            "budget": [calc.num(v) for v in bud] + pad,
            "prior_year": [calc.num(v) for v in pri] + pad,
        }

    # bridges and contributions
    bridge = (
        calc.ebitda_bridge(cur_lines, bud_lines)
        if bud_lines is not None
        else {
            "status": "UNAVAILABLE",
            "reason": "No approved budget comparison: no budget bridge is drawn.",
        }
    )
    prior_bridge = calc.ebitda_bridge(cur_lines, prior_lines)
    if prior_bridge.get("steps"):
        prior_bridge["steps"][0]["step"] = "Prior-year EBITDA"
    names_e = {e: v.get("entity_name") or e for e, v in h["entities"].items()}
    names_b = {b: v.get("bu_name") or b for b, v in h["bus"].items()}
    by_bu = []
    for b, meta in sorted(h["bus"].items()):
        if meta.get("entity_id") not in entities:
            continue
        a = calc.kpis(calc.pl_lines(pl, ytd, bus={b}))
        p = calc.kpis(calc.pl_lines(pl, prior, bus={b}))
        bl = calc.pl_lines(bud_rows, ytd, bus={b}) if budget_ok else None
        bk = calc.kpis(bl) if bl is not None else None
        line_delta = (
            {
                ln: calc.num(
                    calc.pl_lines(pl, ytd, bus={b}).get(ln, Decimal(0))
                    - (bl or {}).get(ln, Decimal(0))
                )
                for ln in calc.EBITDA_LINES
            }
            if bl is not None
            else None
        )
        by_bu.append(
            {
                "bu_id": b,
                "bu_name": names_b[b],
                "entity_id": meta.get("entity_id"),
                "entity_name": names_e.get(meta.get("entity_id"), ""),
                "revenue": calc.num(a["revenue"]),
                "ebitda": calc.num(a["ebitda"]),
                "ebitda_prior": calc.num(p["ebitda"]),
                "ebitda_budget": calc.num(bk["ebitda"]) if bk else None,
                "vs_budget": calc.compare(a["ebitda"], bk["ebitda"], "higher_is_better")
                if bk
                else None,
                "vs_prior": calc.compare(a["ebitda"], p["ebitda"], "higher_is_better"),
                "line_delta_vs_budget": line_delta,
            }
        )
    by_entity = []
    for e in sorted(entities):
        a = calc.kpis(calc.pl_lines(pl, ytd, {e}))
        p = calc.kpis(calc.pl_lines(pl, prior, {e}))
        by_entity.append(
            {
                "entity_id": e,
                "entity_name": names_e.get(e, e),
                "revenue": calc.num(a["revenue"]),
                "ebitda": calc.num(a["ebitda"]),
                "ebitda_prior": calc.num(p["ebitda"]),
                "net_profit": calc.num(a["net_profit"]),
            }
        )
    drivers, _bad_drv = calc.split_finite(
        [r for r in src.drivers if r["entity_id"] in entities], "value"
    )
    pv = []
    for e in sorted(entities):
        rv_cur = calc.pl_lines(pl, ytd, {e}).get("revenue")
        rv_pri = calc.pl_lines(pl, prior, {e}).get("revenue")
        x = calc.price_volume(rv_cur, rv_pri, drivers, ytd, prior, e)
        if x["status"] == "AVAILABLE" or rv_cur:
            pv.append(
                {
                    **x,
                    "entity_id": e,
                    "entity_name": names_e.get(e, e),
                    "reference": "prior_ytd",
                }
            )
    drv = [
        {**d, "entity_name": names_e.get(d["entity_id"], d["entity_id"])}
        for d in calc.driver_changes(drivers, ytd, prior, entities)
    ]
    bs_cut = calc.bs_residuals(src_bs, [cut], entities)

    # second read for drift (DQ-B12/B14): the cache is bypassed only when the caller asked for fresh reads
    rehash = snapshot.hashes(
        snapshot.read(tenant_id, fresh=fresh) if fresh else src, entities, used
    )
    checks = controls.run(
        src,
        entities=entities,
        periods=periods,
        budget=budget,
        outlook=outlook,
        metric_defs=mdefs,
        metric_versions=mv,
        pipeline=pipe,
        hashes=hashes,
        rehash=rehash,
        allowed_entities=allowed,
        currency=ccy,
    )
    status, hard_failures = controls.verdict(checks)
    scope_kind = "GROUP" if entities == set(h["entities"]) else "AUTHORIZED_SUBSET"
    results = {
        "kpis": kpi_rows,
        "positions": positions,
        "unavailable": unavailable,
        "trend": trend,
        "bridge": bridge,
        "prior_bridge": prior_bridge,
        "by_bu": by_bu,
        "by_entity": by_entity,
        "price_volume": {
            "vs_prior_ytd": pv,
            "vs_budget": {
                "status": "UNAVAILABLE",
                "reason": "The approved budget holds no budgeted volumes and prices: a "
                "price/volume split against budget is not drawn.",
            },
        },
        "drivers": drv,
        "balance_sheet_at_cutoff": bs_cut,
        "materiality": dict(zip(("pct", "abs"), _materiality(tenant_id))),
    }
    cases = store.q(
        "SELECT id, bu_id, line, period, state FROM fpa_variance_case WHERE tenant_id=%s AND "
        "period = ANY(%s) AND entity_id = ANY(%s)",
        (tenant_id, list(ytd), sorted(entities)),
    )
    findings = diagnostics.findings(
        results,
        checks,
        periods,
        outlook,
        names_e,
        names_b,
        _materiality(tenant_id),
        pl,
        prior,
        ytd,
        tenant_id,
        entities,
        budget_rows=bud_rows if budget_ok else None,
        cases=cases,
        currency=ccy,
    )
    source_versions = {
        "hashes": hashes,
        "read_at": src.read_at,
        "contract": "budgeting_fpa contract (19 entities)",
        "binding": f"modules/budgeting_fpa/data/bindings/{tenant_id}.yaml",
        "closed_at": str(
            (next((r for r in src.calendar if r["period"] == cut), {}) or {}).get(
                "closed_at"
            )
        ),
        "pipeline_run": pipe.get("run_id"),
    }
    comparison = {
        "approved_budget": None
        if not budget
        else {
            "plan_id": budget["plan_id"],
            "name": budget["name"],
            "status": budget["status"],
            "frozen_hash": budget.get("frozen_hash"),
            "intact": budget.get("intact"),
            "approved_at": budget.get("approved_at"),
            "synthetic": budget.get("synthetic"),
            "comparable_months": ytd if budget_ok else [],
        },
        "draft_budgets_ignored": snapshot.draft_budgets(tenant_id, fy),
        "prior_ytd": {"periods": prior, "label": periods["labels"]["prior_ytd"]},
        "prior_fy": {
            "periods": periods["prior_fy"],
            "complete": periods.get("prior_fy_complete"),
        },
    }
    sh = snapshot.source_hash(hashes)
    results_hash = calc.chash(results)
    value_classes = {
        "current_ytd": "ACTUAL_CLOSED",
        "prior_ytd": "PRIOR_YEAR_ACTUAL",
        "budget": "BUDGET_APPROVED" if budget_ok else "DATA_MISSING",
        "open_months": "OUTLOOK_BUSINESS_RELEASED"
        if outlook["status"] == "RELEASED"
        else "DATA_MISSING",
    }
    allowed_use = (
        "FULL_YEAR_WITH_RELEASED_OUTLOOK"
        if outlook["status"] == "RELEASED"
        else "YTD_ONLY"
    )
    content = {
        "schema_version": SCHEMA_VERSION,
        "tenant_id": tenant_id,
        "project_id": project_id,
        "cutoff": cut,
        "periods": {
            k: periods[k]
            for k in (
                "fiscal_year",
                "current_ytd",
                "prior_ytd",
                "prior_fy",
                "fy_months",
                "missing_outlook",
                "target_fiscal_year",
                "target_horizon",
            )
        },
        "scope": sorted(entities),
        "scope_kind": scope_kind,
        "currency": ccy,
        "source_hash": sh,
        "comparison": {
            "approved_budget": None
            if not comparison["approved_budget"]
            else {
                "plan_id": comparison["approved_budget"]["plan_id"],
                "frozen_hash": comparison["approved_budget"]["frozen_hash"],
                "intact": comparison["approved_budget"]["intact"],
            },
            "prior_ytd": prior,
            "prior_fy_complete": periods.get("prior_fy_complete"),
        },
        "outlook": {
            k: outlook[k]
            for k in ("status", "missing_periods", "business_released_ref")
        },
        "metric_versions": {k: v.get("definition_hash") for k, v in mv.items()},
        "engine": calc.ENGINE_VERSION,
        "ruleset": controls.RULESET_VERSION,
        "results_hash": results_hash,
    }
    limitations = [
        snapshot.TIER_LABELS[prov["tier"]]
        + (": " + prov["note"] if prov.get("note") else ""),
        f"YTD only: {periods['labels']['current_ytd']}; FY{fy} full year is not available "
        f"({', '.join(calc.month_label(p) for p in periods['missing_outlook'])} have no released outlook)."
        if allowed_use == "YTD_ONLY"
        else "Full year combines closed actuals with a released outlook (two classes).",
        "Group figures are the sum of the legal entities (no certified intercompany eliminations).",
        "Historical operating cash flow and CAPEX paid are not certifiable from the contract.",
    ]
    if not budget_ok:
        limitations.append(
            "No verified approved budget: budget comparisons are hidden."
        )
    return {
        "content": content,
        "content_hash": calc.chash(content),
        "source_hash": sh,
        "results": results,
        "results_hash": results_hash,
        "checks": checks,
        "status": status,
        "hard_failures": hard_failures,
        "periods": periods,
        "scope": {
            "entity_ids": sorted(entities),
            "entities": [
                {"entity_id": e, "name": names_e.get(e, e)} for e in sorted(entities)
            ],
            "scope_kind": scope_kind,
        },
        "aggregation_method": "sum_of_legal_entities",
        "currency": ccy,
        "display_scale": co.get("amount_scale"),
        "value_classes": value_classes,
        "source_versions": source_versions,
        "comparison": comparison,
        "metric_versions": mv,
        "outlook": outlook,
        "allowed_use_class": allowed_use,
        "provenance": prov,
        "diagnostics": findings,
        "limitations": limitations,
    }


# ----------------------------------------------------------------------------------------------- read endpoints


def options(
    tenant_id: str, user_id: str, project_id: str | None = None
) -> dict[str, Any]:
    """What a baseline can be prepared from: the closed cutoffs, the visible entities, the approved budget, the
    outlook state — no figures."""
    s = scope(tenant_id, user_id)
    ws = None
    if project_id:
        _project(tenant_id, user_id, project_id)
        ws = _workspace(tenant_id, project_id)
    h = data.hierarchy(tenant_id)
    vis = _visible_entities(tenant_id, s)
    cal = data.periods(tenant_id)
    closed = [r["period"] for r in cal if r.get("status") == "closed"]
    cut = data.cutoff(tenant_id)
    fy = (
        int(next((r["fiscal_year"] for r in cal if r["period"] == cut), int(cut[:4])))
        if cut
        else None
    )
    budget = snapshot.approved_budget(tenant_id, fy) if fy else None
    ws_ents = set((ws or {}).get("entity_scope") or [])
    default = sorted((ws_ents & vis) or vis)
    return {
        "project_id": project_id,
        "cutoff": cut,
        "cutoff_label": calc.month_label(cut) if cut else None,
        "closed_cutoffs": [
            {"period": p, "label": calc.month_label(p)} for p in closed[-12:][::-1]
        ],
        "entities": [
            {
                "entity_id": e,
                "name": (h["entities"][e].get("entity_name") or e),
                "default": e in default,
            }
            for e in sorted(vis)
        ],
        "group_scope": s.all,
        "target_fiscal_year": (ws or {}).get("fiscal_year"),
        "approved_budget": None
        if not budget
        else {
            "plan_id": budget["plan_id"],
            "name": budget["name"],
            "intact": budget["intact"],
        },
        "outlook": snapshot.outlook(tenant_id, []),
        "can_prepare": s.can("fpa:baseline:prepare"),
        "provenance": snapshot.provenance_of(tenant_id, {"status": "NOT_CHECKED"}),
    }


def readiness(
    tenant_id: str, user_id: str, project_id: str, cutoff: str | None = None
) -> dict[str, Any]:
    """A dry run of the controls for the default scope (nothing stored): the readiness the preparer sees first."""
    s = scope(tenant_id, user_id)
    _project(tenant_id, user_id, project_id)
    ws = _workspace(tenant_id, project_id)
    vis = _visible_entities(tenant_id, s)
    ents = (set((ws or {}).get("entity_scope") or []) & vis) or vis
    c = compute(
        tenant_id,
        s,
        project_id=project_id,
        cutoff=cutoff,
        entities=ents,
        target_fiscal_year=(ws or {}).get("fiscal_year"),
    )
    return {
        "project_id": project_id,
        "cutoff": c["content"]["cutoff"],
        "status": c["status"],
        "status_label": STATUS_LABELS[c["status"]],
        "summary": controls.summary(c["checks"]),
        "checks": c["checks"],
        "outlook": c["outlook"],
        "provenance": c["provenance"],
        "source_hash": c["source_hash"],
        "allowed_use_class": c["allowed_use_class"],
        "limitations": c["limitations"],
    }


def _row(tenant_id: str, baseline_id: str) -> dict[str, Any]:
    r = store.q(
        "SELECT * FROM fpa_baseline WHERE tenant_id=%s AND id=%s",
        (tenant_id, baseline_id),
        one=True,
    )
    if not r:
        raise _err(404, "NOT_FOUND", "No such baseline.")
    return r


def _readable(
    tenant_id: str, user_id: str, baseline_id: str
) -> tuple[sc.Scope, dict[str, Any]]:
    """The package, if the reader may see its project and every entity in it (else 403 without any figure)."""
    s = scope(tenant_id, user_id)
    r = _row(tenant_id, baseline_id)
    _project(tenant_id, user_id, r["project_id"])
    vis = _visible_entities(tenant_id, s)
    if not set(r["scope"]["entity_ids"]) <= vis:
        raise _err(
            403,
            "ACCESS_DENIED",
            "This baseline covers entities outside your FP&A scope: it is not shown.",
        )
    return s, r


def _decisions(tenant_id: str, baseline_id: str) -> list[dict[str, Any]]:
    return store.q(
        "SELECT * FROM fpa_baseline_decision WHERE tenant_id=%s AND baseline_id=%s ORDER BY created_at",
        (tenant_id, baseline_id),
    )


def lifecycle(
    tenant_id: str, r: dict[str, Any], decs: list[dict[str, Any]] | None = None
) -> str:
    """The package's status from its decisions (the row never changes)."""
    decs = decs if decs is not None else _decisions(tenant_id, r["id"])
    kinds = {d["kind"] for d in decs}
    if "REJECTED" in kinds:
        return "REJECTED"
    if "SENT_BACK" in kinds or "CERTIFICATION_SENT_BACK" in kinds:
        return "SENT_BACK"
    if "ACCEPTED_FOR_TARGETS" in kinds:
        later = store.q(
            "SELECT 1 FROM fpa_baseline_decision d JOIN fpa_baseline b ON b.tenant_id=d.tenant_id AND "
            "b.id=d.baseline_id WHERE d.tenant_id=%s AND b.project_id=%s AND d.kind='ACCEPTED_FOR_TARGETS' AND "
            "d.created_at > (SELECT created_at FROM fpa_baseline_decision WHERE tenant_id=%s AND baseline_id=%s "
            "AND kind='ACCEPTED_FOR_TARGETS') LIMIT 1",
            (tenant_id, r["project_id"], tenant_id, r["id"]),
            one=True,
        )
        return "SUPERSEDED" if later else "ACCEPTED_FOR_TARGETS"
    if "CERTIFIED" in kinds:
        return "CERTIFIED"
    if "SUBMITTED_FOR_CERTIFICATION" in kinds:
        return "IN_CERTIFICATION"
    return r["status"]


def staleness(
    tenant_id: str, r: dict[str, Any], *, fresh: bool = False
) -> dict[str, Any]:
    """Whether the package's sources, budget or metric definitions changed since it was prepared (§7.4)."""
    key = (tenant_id, r["id"])
    hit = _stale_memo.get(key)
    if hit and not fresh and time.monotonic() - hit[0] < _STALE_TTL:
        return hit[1]
    try:
        src = snapshot.read(tenant_id, fresh=fresh)
        p = r["periods"]
        used = (
            set(p.get("current_ytd") or [])
            | set(p.get("prior_ytd") or [])
            | set(p.get("prior_fy") or [])
        )
        now = snapshot.hashes(src, set(r["scope"]["entity_ids"]), used)
        then = r["source_versions"]["hashes"]
        changed = sorted(k for k in then if then.get(k) != now.get(k))
        ab = (r["comparison_versions"] or {}).get("approved_budget") or {}
        b_now = snapshot.approved_budget(tenant_id, r["fiscal_year"])
        if ab and (
            not b_now
            or b_now["plan_id"] != ab["plan_id"]
            or b_now.get("hash_now") != ab.get("frozen_hash")
        ):
            changed.append("approved_budget")
        mv_now, _ = snapshot.metric_versions(tenant_id)
        mv_then = r["metric_versions"] or {}
        mchanged = sorted(
            k
            for k in mv_then
            if (mv_then[k] or {}).get("definition_hash")
            != (mv_now.get(k) or {}).get("definition_hash")
        )
        changed += [f"metric:{k}" for k in mchanged]
        out = {
            "stale": bool(changed),
            "changed": changed,
            "label": "Baseline requires refresh" if changed else "Sources current",
            "reason": ("Changed since it was prepared: " + ", ".join(changed))
            if changed
            else None,
            "source_hash_now": snapshot.source_hash(now),
        }
    except data.NeedsSetup as exc:
        out = {
            "stale": True,
            "changed": ["source_unavailable"],
            "label": "Source unavailable",
            "reason": str(exc),
        }
    _stale_memo[key] = (time.monotonic(), out)
    return out


def clear_memo() -> None:
    _stale_memo.clear()


def _public(tenant_id: str, r: dict[str, Any], *, full: bool = True) -> dict[str, Any]:
    decs = _decisions(tenant_id, r["id"])
    st = lifecycle(tenant_id, r, decs)
    names = _names(tenant_id)
    runs = store.q(
        "SELECT id, run_no, trigger, verdict, hard_failures, source_current, receipt_hash, created_by, "
        "created_at FROM fpa_baseline_control_run WHERE tenant_id=%s AND baseline_id=%s ORDER BY run_no",
        (tenant_id, r["id"]),
    )
    out = {
        "baseline_id": r["id"],
        "schema_version": SCHEMA_VERSION,
        "project_id": r["project_id"],
        "process_id": r["process_id"],
        "cutoff": r["cutoff"],
        "cutoff_label": calc.month_label(r["cutoff"]),
        "fiscal_year": r["fiscal_year"],
        "target_fiscal_year": r["target_fiscal_year"],
        "scope": r["scope"],
        "scope_kind": r["scope_kind"],
        "aggregation_method": r["aggregation_method"],
        "currency": r["currency"],
        "display_scale": r["display_scale"],
        "amount_unit": r["amount_unit"],
        "periods": r["periods"],
        "value_classes": r["value_classes"],
        "outlook": r["outlook"],
        "allowed_use_class": r["allowed_use_class"],
        "provenance": r["provenance"],
        "status": st,
        "status_label": STATUS_LABELS.get(st, st),
        "initial_status": r["status"],
        "source_hash": r["source_hash"],
        "content_hash": r["content_hash"],
        "results_hash": r["results_hash"],
        "engine_version": r["engine_version"],
        "supersedes_id": r["supersedes_id"],
        "created_by": r["created_by"],
        "created_by_name": names.get(r["created_by"], r["created_by"]),
        "created_at": r["created_at"],
        "limitations": r["limitations"],
        "comparison_versions": r["comparison_versions"],
        "source_versions": r["source_versions"],
        "metric_versions": r["metric_versions"],
        "control_summary": controls.summary(r["controls"]),
        "control_runs": runs,
        "decisions": [
            {
                **{
                    k: d[k]
                    for k in (
                        "id",
                        "kind",
                        "reason",
                        "content_hash",
                        "control_run_id",
                        "work_item_id",
                        "created_at",
                        "acknowledgements",
                    )
                },
                "actor": d["actor"],
                "actor_name": names.get(d["actor"], d["actor"]),
                "actor_role": d["actor_role"],
                "decision_owner": d["decision_owner"],
                "decision_owner_name": names.get(
                    d["decision_owner"] or "", d["decision_owner"]
                ),
            }
            for d in decs
        ],
        "staleness": staleness(tenant_id, r),
        "is_official_target": False,
        "is_approved_budget": False,
    }
    if full:
        out["results"] = r["results"]
        out["controls"] = r["controls"]
        out["diagnostics"] = r["diagnostics"]
        out["manifest"] = r["manifest"]
    return out


def get(tenant_id: str, user_id: str, baseline_id: str) -> dict[str, Any]:
    _s, r = _readable(tenant_id, user_id, baseline_id)
    out = _public(tenant_id, r)
    out["actions"] = actions_for(tenant_id, user_id, r, out)
    return out


def actions_for(
    tenant_id: str, user_id: str, r: dict[str, Any], view: dict[str, Any]
) -> dict[str, Any]:
    """What this reader may do next on this package, and why not (the screens show only these; the API re-checks)."""
    s = sc.of(tenant_id, user_id)
    st, stale = view["status"], view["staleness"]["stale"]
    decs = {d["kind"]: d for d in view["decisions"]}
    preparer = r["created_by"]
    submitter = (decs.get("SUBMITTED_FOR_CERTIFICATION") or {}).get("actor")
    certifier = (decs.get("CERTIFIED") or {}).get("actor")
    out: dict[str, Any] = {}

    def why(ok: bool, reason: str) -> dict[str, Any]:
        return {"allowed": ok, "reason": None if ok else reason}

    out["submit"] = why(
        st in ("CANDIDATE_VALIDATED", "NEEDS_REVIEW")
        and not stale
        and s.can("fpa:baseline:prepare"),
        "Only a candidate whose hard controls pass, with current sources, can be submitted by a "
        "preparer."
        if st not in ("CANDIDATE_VALIDATED", "NEEDS_REVIEW") or stale
        else "Your role does not prepare baselines.",
    )
    out["certify"] = why(
        st == "IN_CERTIFICATION"
        and not stale
        and s.can("fpa:baseline:certify")
        and user_id not in (preparer, submitter),
        "Certification needs the Financial Controller role, a package waiting for certification "
        "with current sources, and someone other than who prepared or submitted it.",
    )
    out["accept"] = why(
        st == "CERTIFIED"
        and not stale
        and s.can("fpa:baseline:accept")
        and user_id not in (preparer, submitter, certifier),
        "Acceptance needs the Head of FP&A role, certified actuals with current sources, and someone "
        "other than who prepared, submitted or certified it.",
    )
    out["recheck"] = why(
        s.can("fpa:baseline:prepare") or s.can("fpa:baseline:certify"),
        "Your role does not run baseline controls.",
    )
    out["prepare_again"] = why(
        s.can("fpa:baseline:prepare"), "Your role does not prepare baselines."
    )
    out["hard_controls_overridable"] = False
    return out


def list_for_project(tenant_id: str, user_id: str, project_id: str) -> dict[str, Any]:
    s = scope(tenant_id, user_id)
    _project(tenant_id, user_id, project_id)
    vis = _visible_entities(tenant_id, s)
    rows = store.q(
        "SELECT * FROM fpa_baseline WHERE tenant_id=%s AND project_id=%s ORDER BY created_at DESC",
        (tenant_id, project_id),
    )
    out = []
    for r in rows:
        if not set(r["scope"]["entity_ids"]) <= vis:
            continue  # not shown, not counted (no existence disclosure)
        v = _public(tenant_id, r, full=False)
        out.append(
            {
                k: v[k]
                for k in (
                    "baseline_id",
                    "cutoff",
                    "cutoff_label",
                    "status",
                    "status_label",
                    "allowed_use_class",
                    "content_hash",
                    "created_at",
                    "created_by_name",
                    "scope_kind",
                    "staleness",
                    "control_summary",
                    "currency",
                )
            }
        )
    return {
        "project_id": project_id,
        "baselines": out,
        "current": next(
            (
                b["baseline_id"]
                for b in out
                if b["status"] not in ("REJECTED", "SENT_BACK", "SUPERSEDED")
            ),
            None,
        ),
    }


def part(tenant_id: str, user_id: str, baseline_id: str, what: str) -> dict[str, Any]:
    """One section of a package (metrics, controls, diagnostics, lineage), each read with the same checks."""
    _s, r = _readable(tenant_id, user_id, baseline_id)
    st = lifecycle(tenant_id, r)
    head = {
        "baseline_id": r["id"],
        "status": st,
        "status_label": STATUS_LABELS.get(st, st),
        "cutoff": r["cutoff"],
        "scope_kind": r["scope_kind"],
        "currency": r["currency"],
        "display_scale": r["display_scale"],
        "content_hash": r["content_hash"],
        "outlook": r["outlook"],
        "allowed_use_class": r["allowed_use_class"],
    }
    if what == "metrics":
        res = r["results"]
        return {
            **head,
            "metrics": res["kpis"],
            "positions": res["positions"],
            "unavailable": res["unavailable"],
            "trend": res["trend"],
            "bridge": res["bridge"],
            "prior_bridge": res["prior_bridge"],
            "by_bu": res["by_bu"],
            "by_entity": res["by_entity"],
            "price_volume": res["price_volume"],
            "drivers": res["drivers"],
            "materiality": res["materiality"],
        }
    if what == "controls":
        runs = store.q(
            "SELECT * FROM fpa_baseline_control_run WHERE tenant_id=%s AND baseline_id=%s ORDER BY "
            "run_no",
            (tenant_id, baseline_id),
        )
        return {
            **head,
            "controls": r["controls"],
            "summary": controls.summary(r["controls"]),
            "runs": runs,
            "ruleset": controls.RULESET_VERSION,
        }
    if what == "diagnostics":
        return {**head, "diagnostics": r["diagnostics"]}
    if what == "lineage":
        return {**head, "lineage": lineage(r)}
    raise _err(404, "NOT_FOUND", "No such section.")


def lineage(r: dict[str, Any]) -> list[dict[str, Any]]:
    """Source → mapping → data product → metric → baseline → Work, each with its version (popup 05G)."""
    sv = r["source_versions"]
    prov = r["provenance"]
    mv = r["metric_versions"] or {}
    pipe = prov.get("pipeline") or {}
    return [
        {
            "step": "Source",
            "label": prov.get("label"),
            "detail": prov.get("warehouse_label"),
            "ref": sv.get("binding"),
        },
        {
            "step": "Pipeline",
            "label": "ETL run" if pipe.get("run_id") else "No ETL run",
            "detail": pipe.get("detail"),
            "ref": pipe.get("run_id"),
        },
        {
            "step": "Mapping",
            "label": "Contract binding",
            "detail": sv.get("contract"),
            "ref": sv.get("binding"),
        },
        {
            "step": "Data snapshot",
            "label": "Ledger rows in scope",
            "detail": "pl_actual",
            "ref": sv["hashes"].get("pl_actual"),
        },
        {
            "step": "Data snapshot",
            "label": "Balances in scope",
            "detail": "bs_balance",
            "ref": sv["hashes"].get("bs_balance"),
        },
        {
            "step": "Calendar",
            "label": f"Closed through {calc.month_label(r['cutoff'])}",
            "detail": f"closed at {sv.get('closed_at')}",
            "ref": sv["hashes"].get("fiscal_period"),
        },
        {
            "step": "Metrics",
            "label": "Registered definitions in force",
            "detail": ", ".join(
                f"{(v or {}).get('name', k)} v{(v or {}).get('version')}"
                for k, v in mv.items()
                if (v or {}).get("version")
            ),
            "ref": None,
        },
        {
            "step": "Baseline",
            "label": f"Package {r['id']}",
            "detail": r["engine_version"],
            "ref": r["content_hash"],
        },
    ]


def diff(tenant_id: str, user_id: str, a: str, b: str) -> dict[str, Any]:
    """Two immutable packages side by side (popup 05I): changed source hashes, periods, metric versions, figures."""
    _s, ra = _readable(tenant_id, user_id, a)
    _s, rb = _readable(tenant_id, user_id, b)
    ha, hb = ra["source_versions"]["hashes"], rb["source_versions"]["hashes"]
    ka = {k["kpi"]: k for k in ra["results"]["kpis"]}
    kb = {k["kpi"]: k for k in rb["results"]["kpis"]}
    figs = []
    for k in ka:
        va, vb = ka[k].get("value"), (kb.get(k) or {}).get("value")
        if va != vb:
            figs.append(
                {
                    "kpi": k,
                    "label": ka[k]["label"],
                    "unit": ka[k]["unit"],
                    "a": va,
                    "b": vb,
                    "delta": None if va is None or vb is None else round(vb - va, 2),
                }
            )
    return {
        "a": a,
        "b": b,
        "currency": rb["currency"],
        "sources_changed": sorted(
            k for k in set(ha) | set(hb) if ha.get(k) != hb.get(k)
        ),
        "cutoff": {"a": ra["cutoff"], "b": rb["cutoff"]},
        "scope_changed": ra["scope"]["entity_ids"] != rb["scope"]["entity_ids"],
        "metric_versions_changed": sorted(
            k
            for k in set(ra["metric_versions"]) | set(rb["metric_versions"])
            if (ra["metric_versions"].get(k) or {}).get("definition_hash")
            != (rb["metric_versions"].get(k) or {}).get("definition_hash")
        ),
        "figures": figs,
        "decisions": {
            "a": [d["kind"] for d in _decisions(tenant_id, a)],
            "b": [d["kind"] for d in _decisions(tenant_id, b)],
        },
    }


def usage(tenant_id: str, user_id: str, baseline_id: str) -> dict[str, Any]:
    _readable(tenant_id, user_id, baseline_id)
    rows = store.q(
        "SELECT * FROM fpa_baseline_usage WHERE tenant_id=%s AND baseline_id=%s ORDER BY created_at",
        (tenant_id, baseline_id),
    )
    return {
        "baseline_id": baseline_id,
        "usage": rows,
        "empty": None if rows else "No downstream usage recorded.",
    }


# ----------------------------------------------------------------------------------------------- prepare


def _scope_for(
    tenant_id: str, s: sc.Scope, ws: dict[str, Any] | None, wanted: list[str] | None
) -> set[str]:
    vis = _visible_entities(tenant_id, s)
    if wanted:
        w = set(wanted)
        if not w <= vis:
            raise _err(
                403,
                "ACCESS_DENIED",
                "The requested scope includes entities outside your FP&A scope.",
            )
        return w
    ws_ents = set((ws or {}).get("entity_scope") or [])
    return (ws_ents & vis) or vis


def prepare(tenant_id: str, user_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Calculate and store a new package for the project (idempotent on the key; content-addressed: the same content
    for the same project returns the existing package, never a duplicate)."""
    s = scope(tenant_id, user_id, "fpa:baseline:prepare")
    project_id = str(body.get("project_id") or "")
    if not project_id:
        raise _err(422, "MISSING_INPUT", "Name the project the baseline belongs to.")
    _p, procs = _project(tenant_id, user_id, project_id)
    ws = _workspace(tenant_id, project_id)
    ents = _scope_for(tenant_id, s, ws, body.get("entity_ids"))
    key = str(body.get("idempotency_key") or "")
    req = store.sha256(
        {
            "p": project_id,
            "c": body.get("cutoff"),
            "e": sorted(ents),
            "t": body.get("target_fiscal_year"),
        }
    )
    hit = _replay(tenant_id, key, "prepare", req)
    if hit:
        return hit
    c = compute(
        tenant_id,
        s,
        project_id=project_id,
        cutoff=body.get("cutoff"),
        entities=ents,
        target_fiscal_year=body.get("target_fiscal_year")
        or (ws or {}).get("fiscal_year"),
        fresh=True,
    )
    existing = store.q(
        "SELECT id FROM fpa_baseline WHERE tenant_id=%s AND project_id=%s AND content_hash=%s",
        (tenant_id, project_id, c["content_hash"]),
        one=True,
    )
    if existing:
        resp = {
            "baseline_id": existing["id"],
            "existing": True,
            "status": c["status"],
            "content_hash": c["content_hash"],
            "note": "The same content was prepared before for this project: no new package.",
        }
        with store.tx() as cur:
            _remember(cur, tenant_id, key, "prepare", req, user_id, resp)
        return resp
    process_id = procs[0]["id"] if procs else None
    manifest = {
        "evidence": [
            {
                "kind": "source_snapshot",
                "ref": f"pl_actual@{c['source_versions']['hashes']['pl_actual']}",
            },
            {
                "kind": "source_snapshot",
                "ref": f"bs_balance@{c['source_versions']['hashes']['bs_balance']}",
            },
            {
                "kind": "calendar",
                "ref": f"fiscal_period@{c['source_versions']['hashes']['fiscal_period']}",
            },
            {
                "kind": "hierarchy",
                "ref": f"hierarchy@{c['source_versions']['hashes']['hierarchy']}",
            },
            *(
                [
                    {
                        "kind": "approved_budget",
                        "ref": f"{c['comparison']['approved_budget']['plan_id']}@"
                        f"{c['comparison']['approved_budget']['frozen_hash']}",
                    }
                ]
                if c["comparison"]["approved_budget"]
                else []
            ),
            *(
                [{"kind": "pipeline_run", "ref": c["provenance"]["pipeline"]["run_id"]}]
                if c["provenance"]["pipeline"].get("run_id")
                else []
            ),
            {
                "kind": "metric_registry",
                "ref": ",".join(
                    f"{k}:v{(v or {}).get('version')}"
                    for k, v in c["metric_versions"].items()
                    if v.get("version")
                ),
            },
        ]
    }
    manifest["manifest_hash"] = calc.chash(manifest["evidence"])

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            bid = store.next_id(cur, tenant_id, "fpa_baseline", "fb")
            run_id = f"{bid}-c1"
            receipt = calc.chash(
                {"checks": c["checks"], "source_hash": c["source_hash"]}
            )
            prior = cur.execute(
                "SELECT id FROM fpa_baseline WHERE tenant_id=%s AND project_id=%s ORDER BY "
                "created_at DESC LIMIT 1",
                (tenant_id, project_id),
            ).fetchone()
            cur.execute(
                "INSERT INTO fpa_baseline (tenant_id, id, project_id, process_id, cutoff, fiscal_year, "
                "target_fiscal_year, scope, scope_kind, aggregation_method, currency, display_scale, amount_unit, "
                "periods, value_classes, source_versions, comparison_versions, metric_versions, outlook, "
                "allowed_use_class, provenance, results, results_hash, control_run_id, controls, diagnostics, manifest, "
                "limitations, source_hash, content_hash, status, engine_version, supersedes_id, request_hash, "
                "created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,"
                "%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    tenant_id,
                    bid,
                    project_id,
                    process_id,
                    c["content"]["cutoff"],
                    c["periods"]["fiscal_year"],
                    c["periods"]["target_fiscal_year"],
                    store.j(c["scope"]),
                    c["scope"]["scope_kind"],
                    c["aggregation_method"],
                    c["currency"],
                    c["display_scale"],
                    "currency_units",
                    store.j(c["content"]["periods"]),
                    store.j(c["value_classes"]),
                    store.j(c["source_versions"]),
                    store.j(c["comparison"]),
                    store.j(c["metric_versions"]),
                    store.j(c["outlook"]),
                    c["allowed_use_class"],
                    store.j(c["provenance"]),
                    store.j(c["results"]),
                    c["results_hash"],
                    run_id,
                    store.j(c["checks"]),
                    store.j(c["diagnostics"]),
                    store.j(manifest),
                    store.j(c["limitations"]),
                    c["source_hash"],
                    c["content_hash"],
                    c["status"],
                    calc.ENGINE_VERSION,
                    prior["id"] if prior else None,
                    req,
                    user_id,
                ),
            )
            cur.execute(
                "INSERT INTO fpa_baseline_control_run (tenant_id, id, baseline_id, run_no, trigger, checks, verdict, "
                "hard_failures, source_hash, source_current, receipt_hash, created_by) VALUES "
                "(%s,%s,%s,1,'prepare',%s,%s,%s,%s,true,%s,%s)",
                (
                    tenant_id,
                    run_id,
                    bid,
                    store.j(c["checks"]),
                    c["status"],
                    store.j(c["hard_failures"]),
                    c["source_hash"],
                    receipt,
                    user_id,
                ),
            )
            ev = store.event(
                cur,
                tenant_id,
                "baseline_prepared",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"baseline:{bid}",
                origin_service=ORIGIN,
                after_state=c["status"],
                payload={
                    "baseline": bid,
                    "project": project_id,
                    "cutoff": c["content"]["cutoff"],
                    "content_hash": c["content_hash"],
                    "source_hash": c["source_hash"],
                    "scope_kind": c["scope"]["scope_kind"],
                    "entities": len(ents),
                    "allowed_use_class": c["allowed_use_class"],
                    "hard_failures": c["hard_failures"],
                    "control_receipt": receipt,
                    "is_official_target": False,
                },
                source_versions={"source_hash": c["source_hash"]},
                idempotency_key=key,
            )
            resp = {
                "baseline_id": bid,
                "status": c["status"],
                "status_label": STATUS_LABELS[c["status"]],
                "content_hash": c["content_hash"],
                "source_versions_hash": c["source_hash"],
                "control_run_ref": run_id,
                "hard_failures": c["hard_failures"],
                "allowed_use_class": c["allowed_use_class"],
                "event_id": ev["id"],
                "warnings": [x for x in c["limitations"][1:2]],
                "existing": False,
            }
            _remember(cur, tenant_id, key, "prepare", req, user_id, resp)
        clear_memo()
        return resp

    try:
        return _once(tenant_id, key, "prepare", req, go)
    except psycopg.errors.UniqueViolation:
        e = store.q(
            "SELECT id FROM fpa_baseline WHERE tenant_id=%s AND project_id=%s AND content_hash=%s",
            (tenant_id, project_id, c["content_hash"]),
            one=True,
        )
        if e:
            return {
                "baseline_id": e["id"],
                "existing": True,
                "status": c["status"],
                "content_hash": c["content_hash"],
            }
        raise


# ----------------------------------------------------------------------------------------------- re-check


def _recheck_core(
    tenant_id: str,
    user_id: str,
    r: dict[str, Any],
    trigger: str,
    cur: Any | None = None,
) -> dict[str, Any]:
    """Re-run every control on the package's scope and cutoff against the source as it is now (fresh reads). The
    package keeps its own result; the new run says whether its sources are still current."""
    s = sc.of(
        tenant_id, r["created_by"]
    )  # the preparer's scope now: a revoked scope fails DQ-B10 (BL-048)
    ents = set(r["scope"]["entity_ids"])
    c = compute(
        tenant_id,
        s,
        project_id=r["project_id"],
        cutoff=r["cutoff"],
        entities=ents,
        target_fiscal_year=r["target_fiscal_year"],
        fresh=True,
    )
    current = (
        c["source_hash"] == r["source_hash"] and c["content_hash"] == r["content_hash"]
    )
    receipt = calc.chash({"checks": c["checks"], "source_hash": c["source_hash"]})

    def write(cu: Any) -> dict[str, Any]:
        n = cu.execute(
            "SELECT coalesce(max(run_no), 0) + 1 AS n FROM fpa_baseline_control_run WHERE tenant_id=%s "
            "AND baseline_id=%s",
            (tenant_id, r["id"]),
        ).fetchone()["n"]
        rid = f"{r['id']}-c{n}"
        cu.execute(
            "INSERT INTO fpa_baseline_control_run (tenant_id, id, baseline_id, run_no, trigger, checks, "
            "verdict, hard_failures, source_hash, source_current, receipt_hash, created_by) VALUES "
            "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                tenant_id,
                rid,
                r["id"],
                n,
                trigger,
                store.j(c["checks"]),
                c["status"],
                store.j(c["hard_failures"]),
                c["source_hash"],
                current,
                receipt,
                user_id,
            ),
        )
        return {
            "control_run_id": rid,
            "run_no": n,
            "verdict": c["status"],
            "hard_failures": c["hard_failures"],
            "source_current": current,
            "receipt_hash": receipt,
            "source_hash_now": c["source_hash"],
            "content_hash_now": c["content_hash"],
            "summary": controls.summary(c["checks"]),
        }

    if cur is not None:
        return write(cur)
    with store.tx() as cu:
        out = write(cu)
        store.event(
            cu,
            tenant_id,
            "baseline_rechecked",
            actor_type="human",
            actor_id=user_id,
            correlation_id=f"baseline:{r['id']}",
            origin_service=ORIGIN,
            after_state=out["verdict"],
            payload={
                "baseline": r["id"],
                "control_run": out["control_run_id"],
                "source_current": current,
                "hard_failures": out["hard_failures"],
                "project": r["project_id"],
            },
        )
    clear_memo()
    return out


def recheck(tenant_id: str, user_id: str, baseline_id: str) -> dict[str, Any]:
    s, r = _readable(tenant_id, user_id, baseline_id)
    if not (s.can("fpa:baseline:prepare") or s.can("fpa:baseline:certify")):
        raise _err(
            403,
            "ACCESS_DENIED",
            sc.denied("fpa:baseline:prepare", "running baseline controls"),
        )
    out = _recheck_core(tenant_id, user_id, r, "recheck")
    out["next"] = (
        "The sources are unchanged: the package stays current."
        if out["source_current"]
        else "STALE_BASELINE: the sources changed since this package was prepared. It is kept as it was; "
        "prepare a new baseline for decisions."
    )
    return out


def _fresh_or_409(
    tenant_id: str,
    user_id: str,
    r: dict[str, Any],
    expected: str | None,
    trigger: str,
    *,
    strict: bool = True,
) -> dict[str, Any]:
    """Re-check the exact package on the current source before a human act (the run is stored either way, so a
    refused decision keeps its evidence). ``strict``: a stale source or a failed hard control refuses the act; a
    send-back or a rejection stays possible on a failing package (the correction route is never closed)."""
    if expected and expected != r["content_hash"]:
        raise _err(
            409,
            "STALE_BASELINE",
            "The package you reviewed is not this version.",
            expected=expected,
            current=r["content_hash"],
        )
    rc = _recheck_core(tenant_id, user_id, r, trigger)
    if not strict:
        return rc
    if not rc["source_current"]:
        raise _err(
            409,
            "STALE_BASELINE",
            "The sources changed since this package was prepared: no decision on it. "
            "Prepare a new baseline.",
            control_run=rc["control_run_id"],
            source_hash_now=rc["source_hash_now"],
        )
    if rc["hard_failures"]:
        raise _err(
            424,
            "FINANCE_CONTROL_FAILED",
            "Hard controls fail on this package: "
            + ", ".join(rc["hard_failures"])
            + ". No role can accept or certify it.",
            hard_failures=rc["hard_failures"],
        )
    return rc


# ----------------------------------------------------------------------------------------------- Work tasks


def _owner_for(
    tenant_id: str,
    role: str,
    perm: str,
    exclude: set[str],
    wanted: str | None,
    *,
    required: bool = True,
) -> str | None:
    from auto_ontology.server.work import permissions  # noqa: PLC0415

    label = {
        "financial_controller": "Financial Controller",
        "head_fpa": "Head of FP&A",
    }[role]
    if wanted:
        if perm not in permissions.permissions_of(tenant_id, wanted):
            raise _err(
                422,
                "INVALID_DECISION_OWNER",
                f"The decision owner must hold the {label} authority.",
            )
        if wanted in exclude:
            raise _err(
                403,
                "SEGREGATION_OF_DUTIES",
                f"The {label} must be someone who did not prepare, submit or "
                "certify this baseline.",
            )
        return wanted
    cands = [
        u for u in permissions.people_with_role(tenant_id, role) if u not in exclude
    ]
    if not cands and not required:
        return None
    if not cands:
        raise _err(
            409,
            "NO_INDEPENDENT_DECIDER",
            f"No {label} other than the people already involved can take this "
            "step: ask your administrator to assign one.",
        )
    return cands[0]


def _task(
    cur: Any,
    tenant_id: str,
    actor: str,
    owner: str | None,
    r: dict[str, Any],
    title: str,
    brief: str,
    kind: str,
    label: str,
    role: str | None = None,
) -> dict[str, Any]:
    from auto_ontology.server.work import items  # noqa: PLC0415

    wi = cur.execute(
        """INSERT INTO work_item (tenant_id, type, title, description, module_id, project_id, state, priority,
               human_owner_id, assignee_role, created_by, labels, impact, source_system, source_id)
           VALUES (%s,'task',%s,%s,'budgeting_fpa',%s,'READY',2,%s,%s,%s,%s,%s,'frontier',%s) RETURNING *""",
        (
            tenant_id,
            title[:200],
            brief[:4000],
            r["project_id"],
            owner,
            None if owner else role,
            actor,
            ["financial baseline", label],
            store.j(
                {
                    "financial_baseline": r["id"],
                    "step": kind,
                    "content_hash": r["content_hash"],
                    "cutoff": r["cutoff"],
                    "is_official_target": False,
                }
            ),
            f"baseline:{r['id']}:{kind}",
        ),
    ).fetchone()
    if owner:
        cur.execute(
            "INSERT INTO work_assignment (tenant_id, work_item_id, actor_type, actor_id, responsibility, "
            "assigned_by) VALUES (%s,%s,'human',%s,'accountable',%s)",
            (tenant_id, wi["id"], owner, actor),
        )
    store.event(
        cur,
        tenant_id,
        "task_created",
        actor_type="human",
        actor_id=actor,
        correlation_id=f"baseline:{r['id']}",
        work_item_id=wi["id"],
        after_state="READY",
        payload={
            "title": title,
            "owner": owner,
            "role": None if owner else role,
            "type": "task",
            "origin": ORIGIN,
            "project": r["project_id"],
        },
    )
    if owner:
        items.notify(
            cur,
            tenant_id,
            owner,
            wi["id"],
            "assigned",
            f"New task for you: {title}",
            f"assigned:{wi['id']}:{owner}",
        )
    return wi


def _complete(
    cur: Any, tenant_id: str, actor: str, work_item_id: str | None, baseline_id: str
) -> None:
    if not work_item_id:
        return
    n = cur.execute(
        "UPDATE work_item SET state='COMPLETED', completed_at=now(), updated_at=now(), "
        "version=version+1 WHERE tenant_id=%s AND id=%s AND state NOT IN ('COMPLETED','CANCELED')",
        (tenant_id, work_item_id),
    ).rowcount
    if n:
        store.event(
            cur,
            tenant_id,
            "task_completed",
            actor_type="human",
            actor_id=actor,
            correlation_id=f"baseline:{baseline_id}",
            work_item_id=work_item_id,
            after_state="COMPLETED",
            payload={"origin": ORIGIN},
        )


def _brief(r: dict[str, Any], st: str) -> str:
    res = r["results"]
    k = {x["kpi"]: x for x in res["kpis"]}
    s = controls.summary(r["controls"])
    ccy = r["currency"]

    def m(v: float | None) -> str:
        return "unavailable" if v is None else f"{v / 1e6:,.1f} million {ccy}"

    lines = [
        f"{r['periods'].get('fiscal_year')} YTD to {calc.month_label(r['cutoff'])} ({r['scope_kind'].lower().replace('_', ' ')}"
        f", {len(r['scope']['entity_ids'])} entities): revenue {m(k['revenue']['value'])}, EBITDA "
        f"{m(k['ebitda']['value'])}.",
        f"Hard controls: {s['hard_passed']} of {s['hard_total']} pass"
        + (f"; next issue {s['next_issue']['id']}." if s.get("next_issue") else "."),
        f"Allowed use: {r['allowed_use_class'].replace('_', ' ').lower().replace('ytd', 'YTD')}; "
        + (
            "no released outlook for "
            + ", ".join(
                calc.month_label(p) for p in r["outlook"].get("missing_periods") or []
            )
            + "."
            if r["outlook"]["status"] != "RELEASED"
            else ""
        ),
        f"{r['provenance'].get('label')}. Status: {STATUS_LABELS.get(st, st)}.",
    ]
    return "\n".join(lines)


def submit_review(
    tenant_id: str, user_id: str, baseline_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """Hand the exact package to a Financial Controller (a Work task); the preparer never certifies it."""
    s, r = _readable(tenant_id, user_id, baseline_id)
    if not s.can("fpa:baseline:prepare"):
        raise _err(
            403,
            "ACCESS_DENIED",
            sc.denied("fpa:baseline:prepare", "submitting a baseline"),
        )
    note = str(body.get("note") or "").strip()
    key = str(body.get("idempotency_key") or "")
    req = store.sha256({"b": baseline_id, "n": note, "o": body.get("decision_owner")})
    hit = _replay(tenant_id, key, f"submit:{baseline_id}", req)
    if hit:
        return hit
    st = lifecycle(tenant_id, r)
    if st == "BLOCKED_HARD":
        raise _err(
            424,
            "FINANCE_CONTROL_FAILED",
            "Hard controls fail: a blocked baseline cannot be submitted.",
        )
    if st not in ("CANDIDATE_VALIDATED", "NEEDS_REVIEW"):
        raise _err(
            409,
            "INVALID_STATE",
            f"This baseline is {STATUS_LABELS.get(st, st).lower()}: it cannot be "
            "submitted again.",
        )
    owner = _owner_for(
        tenant_id,
        "financial_controller",
        "fpa:baseline:certify",
        {user_id, r["created_by"]},
        body.get("decision_owner"),
    )

    def go() -> dict[str, Any]:
        rc = _fresh_or_409(
            tenant_id, user_id, r, body.get("expected_content_hash"), "submit"
        )
        with store.tx() as cur:
            wi = _task(
                cur,
                tenant_id,
                user_id,
                owner,
                r,
                f"Certify the financial baseline · actuals to {calc.month_label(r['cutoff'])}",
                _brief(r, "IN_CERTIFICATION"),
                "certify",
                "certification",
            )
            did = store.next_id(cur, tenant_id, "fpa_baseline_decision", "fbd")
            ev = store.event(
                cur,
                tenant_id,
                "baseline_submitted_for_certification",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"baseline:{baseline_id}",
                work_item_id=wi["id"],
                origin_service=ORIGIN,
                reason=note[:300] or None,
                before_state=st,
                after_state="IN_CERTIFICATION",
                payload={
                    "baseline": baseline_id,
                    "content_hash": r["content_hash"],
                    "control_run": rc["control_run_id"],
                    "decision_owner": owner,
                    "project": r["project_id"],
                },
                idempotency_key=key,
            )
            cur.execute(
                "INSERT INTO fpa_baseline_decision (tenant_id, id, baseline_id, kind, actor, actor_role, "
                "reason, content_hash, control_run_id, work_item_id, decision_owner, event_id) VALUES "
                "(%s,%s,%s,'SUBMITTED_FOR_CERTIFICATION',%s,'preparer',%s,%s,%s,%s,%s,%s)",
                (
                    tenant_id,
                    did,
                    baseline_id,
                    user_id,
                    note or "Submitted for certification.",
                    r["content_hash"],
                    rc["control_run_id"],
                    wi["id"],
                    owner,
                    ev["id"],
                ),
            )
            resp = {
                "baseline_id": baseline_id,
                "status": "IN_CERTIFICATION",
                "work_item_id": wi["id"],
                "decision_owner": owner,
                "decision_owner_name": _names(tenant_id).get(owner, owner),
                "control_run": rc["control_run_id"],
                "event_id": ev["id"],
                "next": "The Financial Controller certifies the closed actuals or sends the package back in the "
                "Task Cockpit. Nothing is accepted or approved yet.",
            }
            _remember(cur, tenant_id, key, f"submit:{baseline_id}", req, user_id, resp)
        clear_memo()
        return resp

    return _once(tenant_id, key, f"submit:{baseline_id}", req, go)


def _reason(body: dict[str, Any]) -> str:
    reason = str(body.get("reason") or "").strip()
    if len(reason) < 10:
        raise _err(422, "MISSING_INPUT", "Give a reason of at least 10 characters.")
    return reason


def certify(
    tenant_id: str, user_id: str, baseline_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """The Financial Controller's accounting sign-off on the exact package (or a send-back). Re-checked on the
    current source; the readiness gate ``baseline_signoff`` (R4-15) is called for real; SoD enforced."""
    s, r = _readable(tenant_id, user_id, baseline_id)
    if not s.can("fpa:baseline:certify"):
        raise _err(
            403,
            "ACCESS_DENIED",
            sc.denied("fpa:baseline:certify", "certifying a baseline"),
        )
    if body.get("override_hard_controls"):
        raise _err(
            403,
            "HARD_CONTROL_NOT_OVERRIDABLE",
            "Hard financial controls cannot be overridden by any role.",
        )
    route = str(body.get("route") or "CERTIFY")
    if route not in CERTIFY_ROUTES:
        raise _err(422, "UNKNOWN_ROUTE", f"The routes are {', '.join(CERTIFY_ROUTES)}.")
    decs = {d["kind"]: d for d in _decisions(tenant_id, baseline_id)}
    sub = decs.get("SUBMITTED_FOR_CERTIFICATION")
    if user_id in (r["created_by"], (sub or {}).get("actor")):
        raise _err(
            403,
            "SEGREGATION_OF_DUTIES",
            "Whoever prepared or submitted a baseline cannot certify it.",
        )
    reason = _reason(body)
    key = str(body.get("idempotency_key") or "")
    req = store.sha256(
        {
            "b": baseline_id,
            "route": route,
            "r": reason,
            "h": body.get("expected_content_hash"),
        }
    )
    hit = _replay(tenant_id, key, f"certify:{baseline_id}", req)
    if hit:
        return hit
    st = lifecycle(tenant_id, r)
    if st != "IN_CERTIFICATION":
        raise _err(
            409,
            "INVALID_STATE",
            f"This baseline is {STATUS_LABELS.get(st, st).lower()}: it is not waiting "
            "for certification.",
        )
    head: str | None = None
    if route == "CERTIFY":
        if (
            r["status"] == "NEEDS_REVIEW"
            and body.get("acknowledge_findings") is not True
        ):
            raise _err(
                422,
                "FINDINGS_NOT_ACKNOWLEDGED",
                "Acknowledge the open review findings to certify.",
            )
        exclude = {user_id, r["created_by"], (sub or {}).get("actor") or ""}
        # no independent Head yet: the acceptance task waits in the Head of FP&A queue (never assigned to someone
        # involved); certification itself does not depend on it
        head = _owner_for(
            tenant_id,
            "head_fpa",
            "fpa:baseline:accept",
            exclude,
            body.get("decision_owner"),
            required=False,
        )

    def go() -> dict[str, Any]:
        rc = _fresh_or_409(
            tenant_id,
            user_id,
            r,
            body.get("expected_content_hash"),
            "certify",
            strict=route == "CERTIFY",
        )
        if (
            route == "CERTIFY"
        ):  # the readiness gate R4-15, wired: sign-off only on passing, current controls
            from auto_ontology.server.projects import readiness  # noqa: PLC0415

            readiness.require_certified(
                tenant_id, "baseline_signoff", baseline_id=baseline_id
            )
        with store.tx() as cur:
            kind = "CERTIFIED" if route == "CERTIFY" else "CERTIFICATION_SENT_BACK"
            after = "CERTIFIED" if route == "CERTIFY" else "SENT_BACK"
            nxt_task = None
            if route == "CERTIFY":
                nxt_task = _task(
                    cur,
                    tenant_id,
                    user_id,
                    head,
                    r,
                    f"Accept the financial baseline for targets · actuals to "
                    f"{calc.month_label(r['cutoff'])}",
                    _brief(r, "CERTIFIED"),
                    "accept",
                    "acceptance",
                    role="head_fpa",
                )
            _complete(
                cur, tenant_id, user_id, (sub or {}).get("work_item_id"), baseline_id
            )
            did = store.next_id(cur, tenant_id, "fpa_baseline_decision", "fbd")
            ev = store.event(
                cur,
                tenant_id,
                f"baseline_{kind.lower()}",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"baseline:{baseline_id}",
                work_item_id=(sub or {}).get("work_item_id"),
                origin_service=ORIGIN,
                reason=reason[:300],
                before_state="IN_CERTIFICATION",
                after_state=after,
                payload={
                    "baseline": baseline_id,
                    "content_hash": r["content_hash"],
                    "control_run": rc["control_run_id"],
                    "receipt": rc["receipt_hash"],
                    "provenance": r["provenance"].get("tier"),
                    "project": r["project_id"],
                    "next_owner": head if route == "CERTIFY" else None,
                    "is_official_target": False,
                },
                idempotency_key=key,
            )
            cur.execute(
                "INSERT INTO fpa_baseline_decision (tenant_id, id, baseline_id, kind, actor, actor_role, "
                "reason, content_hash, control_run_id, work_item_id, decision_owner, acknowledgements, "
                "event_id) VALUES (%s,%s,%s,%s,%s,'financial_controller',%s,%s,%s,%s,%s,%s,%s)",
                (
                    tenant_id,
                    did,
                    baseline_id,
                    kind,
                    user_id,
                    reason[:1000],
                    r["content_hash"],
                    rc["control_run_id"],
                    (nxt_task or {}).get("id"),
                    head if route == "CERTIFY" else None,
                    store.j({"findings": bool(body.get("acknowledge_findings"))}),
                    ev["id"],
                ),
            )
            resp = {
                "baseline_id": baseline_id,
                "decision_id": did,
                "route": route,
                "status": after,
                "control_run": rc["control_run_id"],
                "event_id": ev["id"],
                "work_item_id": (nxt_task or {}).get("id"),
                "decision_owner": head if route == "CERTIFY" else None,
                "next": "The Head of FP&A accepts it for target setting, sends it back or rejects it."
                if route == "CERTIFY"
                else "The preparer prepares a corrected baseline; this one stays in the "
                "audit trail.",
                "certifies": "the closed actuals of this exact package (accounting sign-off); not targets, not "
                "a budget",
            }
            _remember(cur, tenant_id, key, f"certify:{baseline_id}", req, user_id, resp)
        clear_memo()
        return resp

    return _once(tenant_id, key, f"certify:{baseline_id}", req, go)


def decide(
    tenant_id: str, user_id: str, baseline_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """The Head of FP&A's business decision on a certified package: accept it for targets (qualified YTD-only when
    no outlook is released, acknowledged explicitly), send it back or reject it. No route overrides a hard control."""
    s, r = _readable(tenant_id, user_id, baseline_id)
    if not s.can("fpa:baseline:accept"):
        raise _err(
            403,
            "ACCESS_DENIED",
            sc.denied("fpa:baseline:accept", "accepting a baseline"),
        )
    if body.get("override_hard_controls"):
        raise _err(
            403,
            "HARD_CONTROL_NOT_OVERRIDABLE",
            "Hard financial controls cannot be overridden by any "
            "business authority, the Head of FP&A included.",
        )
    route = str(body.get("route") or "")
    if route not in ACCEPT_ROUTES:
        raise _err(422, "UNKNOWN_ROUTE", f"The routes are {', '.join(ACCEPT_ROUTES)}.")
    decs = {d["kind"]: d for d in _decisions(tenant_id, baseline_id)}
    involved = {
        r["created_by"],
        (decs.get("SUBMITTED_FOR_CERTIFICATION") or {}).get("actor"),
        (decs.get("CERTIFIED") or {}).get("actor"),
    }
    if user_id in involved:
        raise _err(
            403,
            "SEGREGATION_OF_DUTIES",
            "Whoever prepared, submitted or certified a baseline cannot accept it.",
        )
    reason = _reason(body)
    key = str(body.get("idempotency_key") or "")
    req = store.sha256(
        {
            "b": baseline_id,
            "route": route,
            "r": reason,
            "h": body.get("expected_content_hash"),
        }
    )
    hit = _replay(tenant_id, key, f"decide:{baseline_id}", req)
    if hit:
        return hit
    st = lifecycle(tenant_id, r)
    if st != "CERTIFIED":
        raise _err(
            409,
            "NOT_CERTIFIED"
            if st in ("CANDIDATE_VALIDATED", "NEEDS_REVIEW", "IN_CERTIFICATION")
            else "INVALID_STATE",
            f"This baseline is {STATUS_LABELS.get(st, st).lower()}: only certified "
            "actuals can be accepted for targets.",
        )
    acks: dict[str, Any] = {}
    if route == "ACCEPT_FOR_TARGETS" and r["allowed_use_class"] == "YTD_ONLY":
        if not flags.ytd_only_allowed():
            raise _err(
                422,
                "YTD_ONLY_NOT_PERMITTED",
                "The target-setting policy does not permit a YTD-only baseline.",
            )
        if body.get("acknowledge_ytd_only") is not True:
            raise _err(
                422,
                "YTD_ONLY_NOT_ACKNOWLEDGED",
                "Acknowledge that the baseline is YTD only (no full-year "
                "figure; the open months stay explicit gaps) to accept it.",
                missing_periods=r["outlook"].get("missing_periods"),
            )
        acks["ytd_only"] = True
    kind = {
        "ACCEPT_FOR_TARGETS": "ACCEPTED_FOR_TARGETS",
        "SEND_BACK": "SENT_BACK",
        "REJECT": "REJECTED",
    }[route]

    def go() -> dict[str, Any]:
        rc = _fresh_or_409(
            tenant_id,
            user_id,
            r,
            body.get("expected_content_hash"),
            "accept",
            strict=route == "ACCEPT_FOR_TARGETS",
        )
        with store.tx() as cur:
            prev = cur.execute(
                "SELECT d.baseline_id FROM fpa_baseline_decision d JOIN fpa_baseline b ON b.tenant_id=d.tenant_id "
                "AND b.id=d.baseline_id WHERE d.tenant_id=%s AND b.project_id=%s AND d.kind='ACCEPTED_FOR_TARGETS' "
                "AND d.baseline_id<>%s",
                (tenant_id, r["project_id"], baseline_id),
            ).fetchall()
            _complete(
                cur,
                tenant_id,
                user_id,
                (decs.get("CERTIFIED") or {}).get("work_item_id"),
                baseline_id,
            )
            did = store.next_id(cur, tenant_id, "fpa_baseline_decision", "fbd")
            ev = store.event(
                cur,
                tenant_id,
                f"baseline_{kind.lower()}",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"baseline:{baseline_id}",
                work_item_id=(decs.get("CERTIFIED") or {}).get("work_item_id"),
                origin_service=ORIGIN,
                reason=reason[:300],
                before_state="CERTIFIED",
                after_state=kind,
                payload={
                    "baseline": baseline_id,
                    "content_hash": r["content_hash"],
                    "control_run": rc["control_run_id"],
                    "allowed_use_class": r["allowed_use_class"],
                    "acknowledgements": acks,
                    "project": r["project_id"],
                    "is_official_target": False,
                    "is_approved_budget": False,
                },
                idempotency_key=key,
            )
            cur.execute(
                "INSERT INTO fpa_baseline_decision (tenant_id, id, baseline_id, kind, actor, actor_role, "
                "reason, content_hash, control_run_id, work_item_id, acknowledgements, event_id) VALUES "
                "(%s,%s,%s,%s,%s,'head_fpa',%s,%s,%s,%s,%s,%s)",
                (
                    tenant_id,
                    did,
                    baseline_id,
                    kind,
                    user_id,
                    reason[:1000],
                    r["content_hash"],
                    rc["control_run_id"],
                    (decs.get("CERTIFIED") or {}).get("work_item_id"),
                    store.j(acks),
                    ev["id"],
                ),
            )
            if kind == "ACCEPTED_FOR_TARGETS":
                # the downstream events of §12.2: a reference/eligibility update, never targets or a budget
                store.event(
                    cur,
                    tenant_id,
                    "finance.baseline.accepted",
                    actor_type="system",
                    actor_id=ORIGIN,
                    correlation_id=f"baseline:{baseline_id}",
                    origin_service=ORIGIN,
                    payload={
                        "baseline": baseline_id,
                        "content_hash": r["content_hash"],
                        "project": r["project_id"],
                        "process": r["process_id"],
                        "coverage_class": r["allowed_use_class"],
                        "source_hash": r["source_hash"],
                        "decision": did,
                    },
                    idempotency_key=f"accepted:{baseline_id}",
                )
                for p in prev:
                    store.event(
                        cur,
                        tenant_id,
                        "finance.baseline.superseded",
                        actor_type="system",
                        actor_id=ORIGIN,
                        correlation_id=f"baseline:{p['baseline_id']}",
                        origin_service=ORIGIN,
                        payload={
                            "baseline": p["baseline_id"],
                            "replaced_by": baseline_id,
                            "project": r["project_id"],
                            "note": "Superseded for future analyses; earlier decisions stand.",
                        },
                        idempotency_key=f"superseded:{p['baseline_id']}:{baseline_id}",
                    )
            resp = {
                "baseline_id": baseline_id,
                "decision_id": did,
                "route": route,
                "status": kind,
                "allowed_use_class": r["allowed_use_class"],
                "event_id": ev["id"],
                "superseded": [p["baseline_id"] for p in prev]
                if kind == "ACCEPTED_FOR_TARGETS"
                else [],
                "is_official_target": False,
                "is_approved_budget": False,
                "next": {
                    "ACCEPTED_FOR_TARGETS": "Target setting may use this exact version as a qualified "
                    "reference. No target or budget is approved here.",
                    "SENT_BACK": "The preparer prepares a corrected baseline.",
                    "REJECTED": "The package is closed; it stays in the audit trail.",
                }[kind],
            }
            _remember(cur, tenant_id, key, f"decide:{baseline_id}", req, user_id, resp)
        clear_memo()
        return resp

    return _once(tenant_id, key, f"decide:{baseline_id}", req, go)


# ----------------------------------------------------------------------------------------------- Step 06 handoff


def _reference(r: dict[str, Any], decision: dict[str, Any]) -> dict[str, Any]:
    p = r["periods"]
    return {
        "baseline_ref": r["id"],
        "baseline_content_hash": r["content_hash"],
        "baseline_status": "ACCEPTED_FOR_TARGETS",
        "allowed_use_class": r["allowed_use_class"],
        "cutoff": r["cutoff"],
        "covered_actual_periods": p.get("current_ytd"),
        "prior_comparable_periods": p.get("prior_ytd"),
        "full_year_outlook_status": r["outlook"].get("status"),
        "missing_outlook_periods": r["outlook"].get("missing_periods"),
        "target_horizon": p.get("target_horizon"),
        "scope_ref": {
            "entity_ids": r["scope"]["entity_ids"],
            "scope_kind": r["scope_kind"],
            "hierarchy_hash": r["source_versions"]["hashes"].get("hierarchy"),
        },
        "metric_versions_ref": calc.chash(
            {
                k: (v or {}).get("definition_hash")
                for k, v in (r["metric_versions"] or {}).items()
            }
        ),
        "control_run_ref": decision.get("control_run_id"),
        "source_versions_hash": r["source_hash"],
        "evidence_manifest_ref": (r["manifest"] or {}).get("manifest_hash"),
        "accepted_decision_id": decision["id"],
        "provenance_tier": r["provenance"].get("tier"),
    }


def reference(tenant_id: str, user_id: str, baseline_id: str) -> dict[str, Any]:
    """The typed BaselineReference for Target Processing (§12.1): only for an accepted, current package."""
    _s, r = _readable(tenant_id, user_id, baseline_id)
    st = lifecycle(tenant_id, r)
    if st != "ACCEPTED_FOR_TARGETS":
        raise _err(
            409,
            "NOT_ACCEPTED",
            f"This baseline is {STATUS_LABELS.get(st, st).lower()}: only an accepted "
            "baseline can feed target setting.",
        )
    d = next(
        x
        for x in _decisions(tenant_id, baseline_id)
        if x["kind"] == "ACCEPTED_FOR_TARGETS"
    )
    return _reference(r, d)


def require_accepted(tenant_id: str, project_id: str) -> dict[str, Any]:
    """The blocking interface for Step 06: the project's accepted, current baseline reference, else 422. A YTD-only
    reference carries its missing months; a consumer needing a full year must refuse it (BL-078)."""
    rows = store.q(
        "SELECT b.* FROM fpa_baseline b JOIN fpa_baseline_decision d ON d.tenant_id=b.tenant_id AND "
        "d.baseline_id=b.id AND d.kind='ACCEPTED_FOR_TARGETS' WHERE b.tenant_id=%s AND b.project_id=%s "
        "ORDER BY d.created_at DESC LIMIT 1",
        (tenant_id, project_id),
    )
    if not rows:
        raise _err(
            422,
            "NO_ACCEPTED_BASELINE",
            "No financial baseline is accepted for this project yet.",
        )
    r = rows[0]
    if staleness(tenant_id, r, fresh=True)["stale"]:
        raise _err(
            409,
            "STALE_BASELINE",
            "The accepted baseline's sources changed: a new baseline must be prepared "
            "and accepted before targets rely on it.",
        )
    d = next(
        x for x in _decisions(tenant_id, r["id"]) if x["kind"] == "ACCEPTED_FOR_TARGETS"
    )
    return _reference(r, d)


def record_usage(
    tenant_id: str,
    actor: str,
    baseline_id: str,
    consumer_kind: str,
    consumer_ref: str,
    *,
    require_full_year: bool = False,
) -> dict[str, Any]:
    """Pin an exact accepted version for a consumer (append-only, idempotent per consumer)."""
    r = _row(tenant_id, baseline_id)
    if lifecycle(tenant_id, r) != "ACCEPTED_FOR_TARGETS":
        raise _err(
            409, "NOT_ACCEPTED", "Only an accepted baseline can be used by a consumer."
        )
    if require_full_year and r["allowed_use_class"] == "YTD_ONLY":
        raise _err(
            422,
            "YTD_ONLY_REFERENCE",
            "This consumer needs a full fiscal year; the baseline is YTD only "
            f"(missing {', '.join(r['outlook'].get('missing_periods') or [])}).",
        )
    with store.tx() as cur:
        uid_ = store.next_id(cur, tenant_id, "fpa_baseline_usage", "fbu")
        cur.execute(
            "INSERT INTO fpa_baseline_usage (tenant_id, id, baseline_id, content_hash, consumer_kind, "
            "consumer_ref, actor) VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (
                tenant_id,
                uid_,
                baseline_id,
                r["content_hash"],
                consumer_kind,
                consumer_ref,
                actor,
            ),
        )
    return {
        "baseline_id": baseline_id,
        "content_hash": r["content_hash"],
        "consumer": consumer_ref,
    }


# ----------------------------------------------------------------------------------------------- gate + Project Space


def certification_state(
    tenant_id: str, *, project_id: str | None = None, baseline_id: str | None = None
) -> dict[str, dict[str, Any]]:
    """For ``projects/readiness.certification`` (R4-15): may the baseline be signed off, may targets be approved?
    Signed off only on a package whose hard controls pass on the current source; targets only on an accepted,
    current package. Fails closed: no package, no sign-off."""
    r = None
    if baseline_id:
        r = store.q(
            "SELECT * FROM fpa_baseline WHERE tenant_id=%s AND id=%s",
            (tenant_id, baseline_id),
            one=True,
        )
    elif project_id:
        r = store.q(
            "SELECT * FROM fpa_baseline WHERE tenant_id=%s AND project_id=%s ORDER BY created_at DESC "
            "LIMIT 1",
            (tenant_id, project_id),
            one=True,
        )
    if not r:
        return {
            "baseline_signoff": {
                "allowed": False,
                "reasons": [
                    "No financial baseline package exists yet: prepare one (Step 05) — certification needs its controls."
                ],
            },
            "target_approval": {
                "allowed": False,
                "reasons": ["No financial baseline is accepted for targets."],
            },
        }
    st = lifecycle(tenant_id, r)
    stale = staleness(tenant_id, r)
    reasons = []
    if r["status"] == "BLOCKED_HARD":
        reasons.append(
            "Hard controls fail on the baseline: "
            + ", ".join(
                c["id"]
                for c in r["controls"]
                if c["severity"] == "HARD"
                and c["outcome"] not in ("PASS", "NOT_APPLICABLE")
            )
        )
    if stale["stale"]:
        reasons.append(
            f"The baseline's sources changed ({', '.join(stale['changed'])}): prepare a new one."
        )
    signoff = {
        "allowed": not reasons,
        "reasons": reasons,
        "baseline_id": r["id"],
        "status": st,
    }
    t_reasons = list(reasons)
    if st != "ACCEPTED_FOR_TARGETS":
        t_reasons.append(
            f"The baseline is {STATUS_LABELS.get(st, st).lower()}, not accepted for targets."
        )
    target = {
        "allowed": not t_reasons,
        "reasons": t_reasons,
        "baseline_id": r["id"],
        "qualification": r["allowed_use_class"],
    }
    return {"baseline_signoff": signoff, "target_approval": target}


def project_references(tenant_id: str, project_id: str) -> list[dict[str, Any]]:
    """Project Space references (Artifacts & evidence): each package with its status and hashes — no figures."""
    try:
        store.ensure()
        rows = store.q(
            "SELECT * FROM fpa_baseline WHERE tenant_id=%s AND project_id=%s ORDER BY created_at",
            (tenant_id, project_id),
        )
    except Exception:  # noqa: BLE001 — a missing store is an absent reference, never an error page
        log.warning("baseline references unreadable for %s", tenant_id, exc_info=True)
        return []
    names = _names(tenant_id)
    out = []
    for r in rows:
        st = lifecycle(tenant_id, r)
        out.append(
            {
                "type": "financial_baseline",
                "ref": r["id"],
                "title": f"Financial baseline · actuals to {calc.month_label(r['cutoff'])}",
                "status": STATUS_LABELS.get(st, st),
                "hash": r["content_hash"],
                "version": f"{r['id']} · {r['allowed_use_class'].replace('_', ' ').lower()} · "
                f"{r['provenance'].get('label')}",
                "owner": names.get(r["created_by"], r["created_by"]),
                "at": r["created_at"],
                "note": "References only: the figures stay in the package and its sources.",
            }
        )
    return out


def latest_for_tenant(tenant_id: str) -> dict[str, Any] | None:
    """The organisation's most relevant package for widgets: the newest accepted, else the newest candidate."""
    r = store.q(
        "SELECT b.* FROM fpa_baseline b JOIN fpa_baseline_decision d ON d.tenant_id=b.tenant_id AND "
        "d.baseline_id=b.id AND d.kind='ACCEPTED_FOR_TARGETS' WHERE b.tenant_id=%s ORDER BY d.created_at "
        "DESC LIMIT 1",
        (tenant_id,),
        one=True,
    )
    return r or store.q(
        "SELECT * FROM fpa_baseline WHERE tenant_id=%s ORDER BY created_at DESC LIMIT 1",
        (tenant_id,),
        one=True,
    )


def latest_for_reader(tenant_id: str, user_id: str) -> dict[str, Any]:
    s = scope(tenant_id, user_id)
    r = latest_for_tenant(tenant_id)
    if not r or not set(r["scope"]["entity_ids"]) <= _visible_entities(tenant_id, s):
        return {"baseline_id": None, "project_id": None}
    return {"baseline_id": r["id"], "project_id": r["project_id"]}


def project_activity(tenant_id: str, user_id: str, project_id: str) -> dict[str, Any]:
    scope(tenant_id, user_id)
    _project(tenant_id, user_id, project_id)
    ev = store.q(
        "SELECT id, event_type, actor_type, actor_id, occurred_at, reason, payload, hash FROM work_event "
        "WHERE tenant_id=%s AND origin_service=%s AND payload->>'project'=%s ORDER BY id DESC LIMIT 200",
        (tenant_id, ORIGIN, project_id),
    )
    return {"project_id": project_id, "events": ev}
