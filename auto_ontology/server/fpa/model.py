"""The integrated plan: engine input from the warehouse and a plan version, the engine run, and its views
(spec v2.0 L3, D2.2, D2.4; ADR-FPA-006).

Input = the organisation's closed actuals and its balance sheet at the cutoff (warehouse, through the binding) + a
forecast version's forward drivers, workforce plan and capex plan (FP&A store) + its treasury policies (typed
settings). The engine (``modules/budgeting_fpa/engine/statements.py``) does every calculation; this module only
assembles, caches by input hash and shapes the result for the screens. Missing inputs are named, never zero-filled:
a missing policy or driver raises NeedsSetup / the engine's input error with the entity, driver and month.
"""

from __future__ import annotations

import threading
from typing import Any

from modules.budgeting_fpa.engine import statements as S

from . import data, settings, store

ACTUAL_MONTHS = 12
_cache: dict[tuple[str, str], tuple[float, Any, Any]] = {}
_lock = threading.Lock()


def plan_choice(tenant_id: str) -> dict[str, Any]:
    """TS-P1-08: the forecast version the dashboards show, and why — the released outlook (published, else approved)
    of the current fiscal year or later; else the newest draft; an older year's released outlook is never shown as
    the current forecast."""
    try:
        cut = data.cutoff(tenant_id)
    except data.NeedsSetup:
        cut = None
    fy = int(cut[:4]) if cut else None
    for status in ("published", "approved"):
        r = store.q("SELECT id, fiscal_year FROM fpa_plan WHERE tenant_id=%s AND kind='forecast' AND status=%s "
                    "AND (%s::int IS NULL OR fiscal_year IS NULL OR fiscal_year >= %s) ORDER BY created_at DESC LIMIT 1",
                    (tenant_id, status, fy, fy), one=True)
        if r:
            return {"plan_id": r["id"], "reason": f"the released ({status}) outlook"
                    + (f" for FY{r['fiscal_year']}" if r.get("fiscal_year") else "")}
    r = store.q("SELECT id FROM fpa_plan WHERE tenant_id=%s AND kind='forecast' AND status='draft' "
                "ORDER BY created_at DESC LIMIT 1", (tenant_id,), one=True)
    if r:
        return {"plan_id": r["id"], "reason": "the newest draft (no outlook released for the current year)"}
    return {"plan_id": None, "reason": "no forecast version"}


def working_plan_id(tenant_id: str) -> str | None:
    """The forecast version the dashboards show (``plan_choice``)."""
    return plan_choice(tenant_id)["plan_id"]


def policies(tenant_id: str) -> S.Policies:
    t = settings.model(tenant_id).treasury
    w = settings.model(tenant_id).workforce
    missing = [k for k, v in (("minimum cash", t.minimum_cash), ("facility limit", t.facility_limit),
                              ("facility rate", t.facility_rate_pct), ("debt rate", t.debt_rate_pct),
                              ("tax rate", t.tax_rate_pct), ("depreciation rate", t.depreciation_rate_annual_pct))
               if v is None]
    if missing:
        raise data.NeedsSetup("Treasury policies not set in Admin → FP&A settings: " + ", ".join(missing) + ".")
    return S.Policies(cash_floor=float(t.minimum_cash), facility_limit=float(t.facility_limit),
                      facility_rate_pct=float(t.facility_rate_pct), debt_rate_pct=float(t.debt_rate_pct),
                      tax_rate=float(t.tax_rate_pct) / 100.0,
                      depreciation_rate_annual=float(t.depreciation_rate_annual_pct) / 100.0,
                      auto_repay_facility=t.auto_repay_facility, bonus_payment_month=w.bonus_payment_month,
                      max_net_debt_to_ebitda=t.max_net_debt_to_ebitda, dividend_entity_id=t.dividend_entity_id,
                      dividend_schedule=dict(t.dividend_schedule), cash_pool_entity_id=t.cash_pool_entity_id)


RELEASED = ("approved", "published", "superseded")


def build_input(tenant_id: str, plan_id: str) -> S.ModelInput:
    """The engine input of a plan version. A released version (approved, published, or superseded since) is read from
    its pinned snapshot (TS-P0-04): later actuals, settings or drivers never change it; they make a new working version."""
    plan = store.q("SELECT id, status FROM fpa_plan WHERE tenant_id=%s AND id=%s", (tenant_id, plan_id), one=True)
    if plan and plan["status"] in RELEASED:
        snap = store.q("SELECT input FROM fpa_plan_snapshot WHERE tenant_id=%s AND plan_id=%s", (tenant_id, plan_id),
                       one=True)
        if snap:
            return S.ModelInput.from_dict(snap["input"])
        inp = _assemble(tenant_id, plan_id)
        pin(None, tenant_id, plan_id, inp, "pinned at its first read after release (released before snapshots)",
            "system")
        return inp
    return _assemble(tenant_id, plan_id)


def pin(cur: Any, tenant_id: str, plan_id: str, inp: S.ModelInput, how: str, actor: str) -> None:
    """Keep a released version's exact input: actuals to the cutoff, drivers, workforce, capex, eliminations and
    policies, with its hash. Written once; a later call changes nothing."""
    args = (tenant_id, plan_id, store.j(inp.to_dict()), S.input_hash(inp), inp.cutoff, how, actor)
    sql = ("INSERT INTO fpa_plan_snapshot (tenant_id, plan_id, input, input_hash, cutoff, how, pinned_by) "
           "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING plan_id")
    if cur is not None:
        cur.execute(sql, args)
    else:
        store.q(sql, args, one=True)


def _assemble(tenant_id: str, plan_id: str) -> S.ModelInput:
    cut = data.cutoff(tenant_id)
    if not cut:
        raise data.NeedsSetup("No closed month in the warehouse: the plan needs actuals up to a cutoff.")
    plan = store.q("SELECT * FROM fpa_plan WHERE tenant_id=%s AND id=%s", (tenant_id, plan_id), one=True)
    if not plan:
        raise data.NeedsSetup(f"No plan version {plan_id}.")
    horizon = settings.model(tenant_id).planning.default_horizon_months
    periods = S.forward_periods(cut, horizon)
    ents = sorted(data.read(tenant_id, "legal_entity"), key=lambda e: (e.get("parent_entity_id") is not None,
                                                                        e.get("entity_code") or e["entity_id"]))
    hist = sorted({r["period"] for r in data.periods(tenant_id) if r.get("status") == "closed"})[-ACTUAL_MONTHS:]
    pl = data.read(tenant_id, "pl_actual")
    bs = data.read(tenant_id, "bs_balance")
    to_rep = translator(tenant_id, ents)  # TS-P1-01: every amount in the reporting currency before entities are added
    actuals: dict[str, dict[str, dict[str, float]]] = {}
    for r in pl:
        if r["period"] in hist:
            a = actuals.setdefault(r["entity_id"], {}).setdefault(r["period"], {})
            a[r["line"]] = a.get(r["line"], 0.0) + to_rep(r, float(r["amount"]), "average")
    opening: dict[str, dict[str, float]] = {}
    for r in bs:
        if r["period"] in hist:
            a = actuals.setdefault(r["entity_id"], {}).setdefault(r["period"], {})
            a[r["line"]] = a.get(r["line"], 0.0) + to_rep(r, float(r["balance"]), "closing")
        if r["period"] == cut:
            o = opening.setdefault(r["entity_id"], {})
            o[r["line"]] = o.get(r["line"], 0.0) + to_rep(r, float(r["balance"]), "closing")
    drivers: dict[str, dict[str, dict[str, float]]] = {}
    all_ids = [e["entity_id"] for e in ents]
    for r in store.q("SELECT driver_id, entity_id, period, value FROM fpa_driver_value WHERE tenant_id=%s AND plan_id=%s",
                     (tenant_id, plan_id)):
        if r["driver_id"] not in S.ENTITY_DRIVERS:
            continue  # a register driver the engine does not read (e.g. a market series): shown, not calculated
        for eid in (all_ids if r["entity_id"] == "*" else [r["entity_id"]]):
            drivers.setdefault(eid, {}).setdefault(r["driver_id"], {})[r["period"]] = float(r["value"])
    # workforce: per entity per month, departments summed; unit cost and benefit/bonus rates FTE-weighted
    fte_cut: dict[tuple[str, str, str], float] = {}
    for r in data.read(tenant_id, "headcount_monthly"):
        if r["period"] == cut:
            fte_cut[(r["entity_id"], r["bu_id"], r["department"])] = float(r["closing_fte"])
    wf: dict[str, dict[str, dict[str, float]]] = {}
    weights: dict[str, dict[str, float]] = {}
    # TS-P1-02: each department's FTE projected month by month (hires, exits, transfers) weighs its unit cost in that
    # month — a department that opens with no staff and hires counts with the staff it has, not with zero
    fte_now: dict[tuple[str, str, str], float] = dict(fte_cut)
    for r in store.q("SELECT * FROM fpa_workforce_plan WHERE tenant_id=%s AND plan_id=%s ORDER BY period", (tenant_id, plan_id)):
        e, p = r["entity_id"], r["period"]
        row = wf.setdefault(e, {}).setdefault(p, {"hires": 0.0, "exits": 0.0, "transfers_in": 0.0, "transfers_out": 0.0,
                                                  "cost_per_fte_month": 0.0, "benefits_pct": 0.0, "bonus_pct": 0.0})
        for k in ("hires", "exits", "transfers_in", "transfers_out"):
            row[k] += float(r[k])
        key = (e, r["bu_id"], r["department"])
        before = fte_now.get(key, 0.0)
        after = max(before + float(r["hires"]) - float(r["exits"]) + float(r["transfers_in"]) - float(r["transfers_out"]),
                    0.0)
        fte_now[key] = after
        wgt = max((before + after) / 2.0, 1e-9)  # the month's average FTE of the department
        weights.setdefault(e, {})[p] = weights.get(e, {}).get(p, 0.0) + wgt
        for k in ("cost_per_fte_month", "benefits_pct", "bonus_pct"):
            row[k] += float(r[k]) * wgt
    for e, rows in wf.items():
        for p, row in rows.items():
            w = weights[e][p]
            for k in ("cost_per_fte_month", "benefits_pct", "bonus_pct"):
                row[k] = row[k] / w
        first = min(rows)
        rows[first]["opening_fte"] = sum(v for (ent, _b, _d), v in fte_cut.items() if ent == e)
    capex: dict[str, dict[str, float]] = {}
    for r in store.q("SELECT entity_id, period, sum(amount) AS amount FROM fpa_capex_plan WHERE tenant_id=%s AND plan_id=%s "
                     "GROUP BY entity_id, period", (tenant_id, plan_id)):
        capex.setdefault(r["entity_id"], {})[r["period"]] = float(r["amount"])
    check_opening(ents, opening, settings.model(tenant_id).planning.opening_not_applicable, cut)
    entities = [S.EntityBaseline(entity_id=e["entity_id"], opening={k: opening.get(e["entity_id"], {}).get(k, 0.0)
                                                                    for k in S.BS_LINES},
                                 actuals=actuals.get(e["entity_id"], {}),
                                 drivers={d: dict(v) for d, v in drivers.get(e["entity_id"], {}).items()})
                for e in ents]
    pol = policies(tenant_id)
    pool_opening: dict[str, float] = {}
    t = settings.model(tenant_id).treasury
    if pol.cash_pool_entity_id:
        for r in bs:
            if r["period"] != cut or r["entity_id"] == pol.cash_pool_entity_id:
                continue
            if r["account_id"] == t.cash_pool_asset_account:
                pool_opening[r["entity_id"]] = pool_opening.get(r["entity_id"], 0.0) + float(r["balance"])
            elif r["account_id"] == t.cash_pool_liability_account:
                pool_opening[r["entity_id"]] = pool_opening.get(r["entity_id"], 0.0) - float(r["balance"])
    from . import intercompany  # noqa: PLC0415 — TS-P0-03: the group plan is net of intercompany

    return S.ModelInput(cutoff=cut, periods=periods, entities=entities, policies=pol, workforce=wf, capex=capex,
                        eliminations=intercompany.eliminations(tenant_id, [e["entity_id"] for e in ents]),
                        pool_opening=pool_opening)


def translator(tenant_id: str, ents: list[dict[str, Any]]) -> Any:
    """TS-P1-01: an amount in another currency than the company's reporting currency is translated before it is added —
    P&L lines at the month's average rate, balances at the month's closing rate (the last rate of the month), both from
    ``fx_rate``. A row's currency is its own, else its entity's functional currency, else the reporting currency. A
    missing rate stops the plan, naming the currency and month: an untranslated amount is never added."""
    comp = data.read(tenant_id, "company")
    rep = (comp[0].get("reporting_currency") if comp else None) or None
    functional = {e["entity_id"]: e.get("functional_currency") for e in ents}
    rates: dict[tuple[str, str], list[tuple[str, float]]] = {}
    loaded = False

    def rate(cur: str, period: str, kind: str) -> float:
        nonlocal loaded
        if not loaded:
            for r in data.read(tenant_id, "fx_rate"):
                if r.get("to_currency") == rep:
                    d = str(r["rate_date"])
                    rates.setdefault((r["from_currency"], d[:7]), []).append((d, float(r["rate"])))
            loaded = True
        got = sorted(rates.get((cur, period), []))
        if not got:
            raise data.NeedsSetup(f"No {cur} to {rep} exchange rate for {period}: load it into fx_rate before the plan "
                                  "can add this entity's amounts to the group.")
        return got[-1][1] if kind == "closing" else sum(v for _, v in got) / len(got)

    def to_rep(row: dict[str, Any], amount: float, kind: str) -> float:
        cur = row.get("currency") or functional.get(row["entity_id"]) or rep
        if not rep or not cur or cur == rep:
            return amount
        return amount * rate(cur, row["period"], kind)

    return to_rep


def check_opening(ents: list[dict[str, Any]], opening: dict[str, dict[str, float]],
                  not_applicable: dict[str, list[str]], cut: str) -> None:
    """TS-P0-02: every balance-sheet line of every entity is in the opening balance sheet at the cutoff — a source row,
    a zero row being a real zero — or declared not applicable for that entity (Admin → Modules → planning). A missing
    line is never read as 0: two missing lines (receivables and payables) would still let the balance sheet tie."""
    gaps = {}
    for e in ents:
        eid = e["entity_id"]
        na = set(not_applicable.get(eid, []))
        miss = [k for k in S.BS_LINES if k not in opening.get(eid, {}) and k not in na]
        if miss:
            gaps[eid] = miss
    if gaps:
        named = "; ".join(f"{(next((x.get('entity_code') for x in ents if x['entity_id'] == eid), None) or eid)}: "
                          f"{', '.join(lines)}" for eid, lines in sorted(gaps.items()))
        raise data.NeedsSetup(f"The opening balance sheet of {cut} is incomplete — {named}. Load these lines (a line "
                              "that is zero as a row of 0), or declare them not applicable for that entity.")


def run(tenant_id: str, plan_id: str) -> tuple[S.ModelInput, S.ModelResult]:
    """The engine run for a plan version. TS-P1-03: the input is assembled on every read and the cached result is reused
    only while its input hash is the same — a changed driver, setting, rule or closed month always recalculates."""
    key = (tenant_id, plan_id)
    inp = build_input(tenant_id, plan_id)
    h = S.input_hash(inp)
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] == h:
            return hit[1], hit[2]
    res = S.run(inp)
    with _lock:
        _cache[key] = (h, inp, res)
    return inp, res


def status(inp: S.ModelInput, res: S.ModelResult) -> dict[str, Any]:
    """TS-P1-04/05: how far a result may be relied on — ``FAILED_CONTROL`` (an engine check failed: no KPI is shown as
    a figure), ``INCOMPLETE`` (a closed month without P&L or balance-sheet rows for an entity), else ``VERIFIED``."""
    failed = [c.get("control_id") for c in res.checks if c.get("status") != "PASS"]
    if failed or not res.ok:
        return {"status": "FAILED_CONTROL", "failed": failed, "missing": []}
    missing = [f"{e.entity_id} {p}" for e in inp.entities for p in sorted({p for x in inp.entities for p in x.actuals})
               if not e.actuals.get(p)]
    return {"status": "INCOMPLETE" if missing else "VERIFIED", "failed": [], "missing": missing}


def clear(tenant_id: str | None = None) -> None:
    with _lock:
        for k in [k for k in _cache if tenant_id is None or k[0] == tenant_id]:
            _cache.pop(k, None)


def kpis(res: S.ModelResult, entity_id: str | None = None) -> dict[str, float | None]:
    lines = res.lines(entity_id)
    return {n: S.kpi_value(lines, res.periods, n) for n in S.KPI_NAMES}


def statements(res: S.ModelResult, entity_id: str | None = None, months: int = 6) -> dict[str, Any]:
    """The Financial Forecast view: the last ``months`` closed months (actuals, immutable) left of the cutoff, the
    forward months, and the forward total — per statement, from the same run."""
    lines = res.lines(entity_id)
    act = res.actuals.get(entity_id or "group", {})
    hist = sorted(act)[-months:]
    sections = {}
    for sec, names in (("pl", S.PL_LINES + S.PL_SUBTOTALS + S.RATIO_LINES), ("bs", S.BS_LINES), ("cf", S.CF_LINES),
                       ("workforce", S.WORKFORCE_LINES)):
        rows = []
        for n in names:
            fwd = {p: lines.get(n, {}).get(p) for p in res.periods}
            hv = {p: act.get(p, {}).get(n) for p in hist}
            flow = sec in ("pl", "cf") and n not in ("opening_cash", "closing_cash", "unfunded_shortfall") \
                and not n.endswith("_pct")
            total = sum(v or 0.0 for v in fwd.values()) if flow else None
            rows.append({"line": n, "actual": hv, "forecast": fwd, "total": total, "kind": "flow" if flow else "position"})
        sections[sec] = rows
    return {"cutoff": res.cutoff, "actual_periods": hist, "periods": res.periods, "sections": sections,
            "checks": res.checks, "input_hash": res.input_hash, "engine_version": res.engine_version,
            "warnings": res.warnings}
