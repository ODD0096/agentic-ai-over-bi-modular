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
import time
from typing import Any

from modules.budgeting_fpa.engine import statements as S

from . import data, settings, store

TTL_S = 60.0
ACTUAL_MONTHS = 12
_cache: dict[tuple[str, str], tuple[float, Any, Any]] = {}
_lock = threading.Lock()


def working_plan_id(tenant_id: str) -> str | None:
    """The forecast version the dashboards show: the released outlook, else the newest draft (labelled Draft)."""
    for status in ("published", "approved", "draft"):
        r = store.q("SELECT id FROM fpa_plan WHERE tenant_id=%s AND kind='forecast' AND status=%s "
                    "ORDER BY created_at DESC LIMIT 1", (tenant_id, status), one=True)
        if r:
            return r["id"]
    return None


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


def build_input(tenant_id: str, plan_id: str) -> S.ModelInput:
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
    actuals: dict[str, dict[str, dict[str, float]]] = {}
    for r in pl:
        if r["period"] in hist:
            a = actuals.setdefault(r["entity_id"], {}).setdefault(r["period"], {})
            a[r["line"]] = a.get(r["line"], 0.0) + float(r["amount"])
    opening: dict[str, dict[str, float]] = {}
    for r in bs:
        if r["period"] in hist:
            a = actuals.setdefault(r["entity_id"], {}).setdefault(r["period"], {})
            a[r["line"]] = a.get(r["line"], 0.0) + float(r["balance"])
        if r["period"] == cut:
            o = opening.setdefault(r["entity_id"], {})
            o[r["line"]] = o.get(r["line"], 0.0) + float(r["balance"])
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
    for r in store.q("SELECT * FROM fpa_workforce_plan WHERE tenant_id=%s AND plan_id=%s ORDER BY period", (tenant_id, plan_id)):
        e, p = r["entity_id"], r["period"]
        row = wf.setdefault(e, {}).setdefault(p, {"hires": 0.0, "exits": 0.0, "transfers_in": 0.0, "transfers_out": 0.0,
                                                  "cost_per_fte_month": 0.0, "benefits_pct": 0.0, "bonus_pct": 0.0})
        for k in ("hires", "exits", "transfers_in", "transfers_out"):
            row[k] += float(r[k])
        wgt = max(fte_cut.get((e, r["bu_id"], r["department"]), 0.0), 1e-9)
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
    return S.ModelInput(cutoff=cut, periods=periods, entities=entities, policies=pol, workforce=wf, capex=capex,
                        eliminations=[], pool_opening=pool_opening)


def run(tenant_id: str, plan_id: str) -> tuple[S.ModelInput, S.ModelResult]:
    """The engine run for a plan version (cached briefly per organisation and version, and by input hash)."""
    key = (tenant_id, plan_id)
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < TTL_S:
            return hit[1], hit[2]
    inp = build_input(tenant_id, plan_id)
    res = S.run(inp)
    with _lock:
        _cache[key] = (now, inp, res)
    return inp, res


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
