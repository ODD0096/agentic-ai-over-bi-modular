"""Scenarios and Drivers (spec v2.0 D2.3, D2.5, L2; M05-F01…F10).

A scenario is a branch: an immutable base (a forecast version, identified by its engine input hash) plus deltas on
business drivers. A preview is computed and shown, never stored or presented as a forecast (``is_official: false``);
saving stores the branch and its result hash; the approved plan never changes. Sensitivity, Monte Carlo and the
optimiser run on the same engine and are stored as runs with their seed/configuration so they can be replayed.

Drivers: the register of business assumptions (owner, unit, range, source) with their values in the working version.
``test`` previews a change; ``record`` writes it into the working (draft) forecast version with the old value, the
new value, the reason and the person — the change log is append-only. A released outlook is never edited: recording
starts a new draft version from it.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from modules.budgeting_fpa.engine import montecarlo as MC
from modules.budgeting_fpa.engine import optimize as OPT
from modules.budgeting_fpa.engine import scenario as SC
from modules.budgeting_fpa.engine import sensitivity as SE
from modules.budgeting_fpa.engine import statements as S

from . import data, model, scope as sc, settings, store

HEADLINES = ("revenue", "ebitda", "net_profit", "closing_cash")


def _err(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message, **extra})


def _engine(fn: Any, *a: Any, **kw: Any) -> Any:
    try:
        return fn(*a, **kw)
    except S.EngineInputError as exc:
        raise _err(422, getattr(exc, "code", "MISSING_INPUT") or "MISSING_INPUT", str(exc)) from exc


def _base(tenant_id: str, plan_id: str | None) -> tuple[str, S.ModelInput, S.ModelResult]:
    pid = plan_id or model.working_plan_id(tenant_id)
    if not pid:
        raise _err(409, "MISSING_INPUT", "No forecast version yet: start a forecast cycle.")
    try:
        inp, res = model.run(tenant_id, pid)
    except data.NeedsSetup as exc:
        raise _err(409, "MISSING_INPUT", str(exc)) from exc
    return pid, inp, res


def _deltas(raw: list[dict[str, Any]], inp: S.ModelInput) -> list[SC.Delta]:
    out = []
    for d in raw or []:
        x = {k: d.get(k) for k in ("driver_id", "period_from", "entity_id", "new_value", "pct_change", "abs_change", "reason")
             if d.get(k) is not None}
        x.setdefault("period_from", inp.periods[0])
        out.append(_engine(SC.as_delta, x))
    return out


def _summary(pv: dict[str, Any]) -> dict[str, Any]:
    return {"kpis": pv["kpis"], "feasible": pv["feasible"], "constraints": pv["constraints"],
            "checks": [{k: c.get(k) for k in ("control_id", "status", "max_abs_diff")} for c in pv["checks"]],
            "changed_drivers": pv["changed_drivers"], "result_hash": pv["result_hash"], "base_hash": pv["base_hash"]}


def _store_run(cur: Any, tenant_id: str, s: sc.Scope, scenario_id: str | None, kind: str, inp_hash: str, res_hash: str,
               config: dict[str, Any], summary: dict[str, Any], result: dict[str, Any]) -> str:
    rid = store.next_id(cur, tenant_id, "fpa_scenario_run", "run")
    cur.execute("INSERT INTO fpa_scenario_run (tenant_id, id, scenario_id, kind, input_hash, result_hash, engine_version, "
                "config, summary, result, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (tenant_id, rid, scenario_id, kind, inp_hash, res_hash, S.ENGINE_VERSION, store.j(config),
                 store.j(summary), store.j(result), s.user_id))
    return rid


# ----------------------------------------------------------------------------------------------- the tab


def driver_register(tenant_id: str, plan_id: str | None = None) -> list[dict[str, Any]]:
    pid = plan_id or model.working_plan_id(tenant_id)
    defs = store.q("SELECT * FROM fpa_driver WHERE tenant_id=%s AND status='active' ORDER BY section, driver_id, entity_id",
                   (tenant_id,))
    vals = store.q("SELECT driver_id, entity_id, period, value FROM fpa_driver_value WHERE tenant_id=%s AND plan_id=%s",
                   (tenant_id, pid)) if pid else []
    by: dict[tuple[str, str], dict[str, float]] = {}
    for v in vals:
        by.setdefault((v["driver_id"], v["entity_id"]), {})[v["period"]] = v["value"]
    last = {(r["driver_id"], r["entity_id"]): r for r in store.q(
        """SELECT DISTINCT ON (driver_id, entity_id) * FROM fpa_driver_change WHERE tenant_id=%s
           ORDER BY driver_id, entity_id, recorded_at DESC""", (tenant_id,))}
    out = []
    for d in defs:
        series = by.get((d["driver_id"], d["entity_id"]), {})
        first = min(series) if series else None
        ch = last.get((d["driver_id"], d["entity_id"]))
        out.append({**d, "current": series.get(first) if first else None, "effective_from": first,
                    "periods": len(series), "last_change": ch})
    return out


def scenarios_view(tenant_id: str, s: sc.Scope) -> dict[str, Any]:
    sc.require_group(s)  # TS-P0-01: scenarios run on the group result
    pid, inp, res = _base(tenant_id, None)
    scen = store.q("SELECT * FROM fpa_scenario WHERE tenant_id=%s AND status <> 'withdrawn' ORDER BY created_at", (tenant_id,))
    out = []
    for x in scen:
        run = store.q("SELECT summary, result_hash, created_at FROM fpa_scenario_run WHERE tenant_id=%s AND scenario_id=%s "
                      "AND kind='preview' ORDER BY created_at DESC LIMIT 1", (tenant_id, x["id"]), one=True)
        stale = x["base_hash"] != res.input_hash
        out.append({**x, "summary": (run or {}).get("summary"), "stale": stale,
                    "stale_reason": "The base forecast changed since this scenario was saved: preview it again."
                    if stale else None})
    base_k = model.kpis(res)
    # sliders only for drivers the engine input carries: a business driver without an engine link (e.g. a fuel price)
    # stays on the Drivers tab, it cannot be shocked here
    reg = driver_register(tenant_id, pid)
    carried = {d for d in {r["driver_id"] for r in reg} if SC.driver_entities(inp, d)}
    controls = [d for d in reg if d["driver_id"] in carried]
    return {"base_plan_id": pid, "base_hash": res.input_hash, "cutoff": inp.cutoff, "periods": inp.periods,
            "base_kpis": base_k, "scenarios": out, "controls": controls,
            "group": {k: res.group.get(k) for k in ("revenue", "ebitda", "net_profit", "closing_cash")}}


def preview(tenant_id: str, s: sc.Scope, deltas: list[dict[str, Any]], plan_id: str | None = None) -> dict[str, Any]:
    sc.require_group(s)  # TS-P0-01: scenarios run on the group result
    if not s.can("fpa:scenario:preview"):
        raise _err(403, "ACCESS_DENIED", sc.denied("fpa:scenario:preview", "previewing a scenario"), permission="fpa:scenario:preview")
    pid, inp, res = _base(tenant_id, plan_id)
    ds = _deltas(deltas, inp)
    pv = _engine(SC.preview, inp, ds, base_result=res)
    return {**pv, "base_plan_id": pid}


def save(tenant_id: str, s: sc.Scope, name: str, kind: str, deltas: list[dict[str, Any]], note: str = "",
         plan_id: str | None = None) -> dict[str, Any]:
    """Save a branch: base hash + deltas + the preview's result hash. The base plan is not touched (M05-F01)."""
    sc.require_group(s)  # TS-P0-01: scenarios run on the group result
    if not s.can("fpa:scenario:save"):
        raise _err(403, "ACCESS_DENIED", sc.denied("fpa:scenario:save", "saving a scenario"), permission="fpa:scenario:save")
    name = (name or "").strip()
    if not 3 <= len(name) <= 80:
        raise _err(422, "MISSING_INPUT", "A scenario name of 3 to 80 characters.")
    if kind not in ("base", "upside", "downside", "custom"):
        raise _err(422, "MISSING_INPUT", "kind is base, upside, downside or custom.")
    pid, inp, res = _base(tenant_id, plan_id)
    ds = _deltas(deltas, inp)
    pv = _engine(SC.preview, inp, ds, base_result=res)
    bh = SC.ScenarioBranch(base_hash=res.input_hash, deltas=tuple(ds), name=name).branch_hash
    with store.tx() as cur:
        sid = store.next_id(cur, tenant_id, "fpa_scenario", "sc")
        cur.execute("INSERT INTO fpa_scenario (tenant_id, id, name, kind, base_plan_id, base_hash, deltas, branch_hash, status, "
                    "owner, note) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'saved',%s,%s)",
                    (tenant_id, sid, name, kind, pid, res.input_hash, store.j([d.to_dict() for d in ds]), bh, s.user_id,
                     (note or "")[:1000]))
        rid = _store_run(cur, tenant_id, s, sid, "preview", pv["adjusted_input_hash"], pv["result_hash"],
                         {"deltas": [d.to_dict() for d in ds]}, _summary(pv), {"kpis": pv["kpis"]})
        store.event(cur, tenant_id, "fpa_scenario_saved", actor_type="human", actor_id=s.user_id,
                    correlation_id=f"fpa-scenario:{sid}", origin_service="fpa",
                    payload={"scenario": sid, "base_hash": res.input_hash, "branch_hash": bh, "run": rid,
                             "feasible": pv["feasible"]})
    return {"scenario_id": sid, "branch_hash": bh, "run_id": rid, "preview": pv}


def _scenario_input(tenant_id: str, scenario_id: str | None) -> tuple[str | None, S.ModelInput]:
    """The saved branch's input: its OWN base version, re-checked against the base hash it was saved with. A base that
    changed since is refused (STALE_VERSION), never silently replaced by the current working plan (spec 01 SR-01)."""
    if not scenario_id:
        return None, _base(tenant_id, None)[1]
    x = store.q("SELECT * FROM fpa_scenario WHERE tenant_id=%s AND id=%s", (tenant_id, scenario_id), one=True)
    if not x:
        raise _err(404, "NOT_FOUND", "No such scenario.")
    _pid, inp, res = _base(tenant_id, x["base_plan_id"])
    if res.input_hash != x["base_hash"]:
        raise _err(409, "STALE_VERSION", f"The base of scenario {x['name']} changed since it was saved: preview and "
                   "save it again on the current base (an explicit rebase).", scenario_id=scenario_id,
                   saved_base_hash=x["base_hash"], current_base_hash=res.input_hash)
    return scenario_id, _engine(SC.apply_deltas, inp, _deltas(x["deltas"], inp))


def sensitivity(tenant_id: str, s: sc.Scope, driver_ids: list[str], pct: float | None = None,
                scenario_id: str | None = None) -> dict[str, Any]:
    sc.require_group(s)  # TS-P0-01: scenarios run on the group result
    if not s.can("fpa:scenario:preview"):
        raise _err(403, "ACCESS_DENIED", sc.denied("fpa:scenario:preview", "running a sensitivity"), permission="fpa:scenario:preview")
    cfg = settings.model(tenant_id).scenarios
    sid, inp = _scenario_input(tenant_id, scenario_id)
    r = _engine(SE.one_way, inp, driver_ids, pct=pct or cfg.sensitivity_pct)
    with store.tx() as cur:
        rid = _store_run(cur, tenant_id, s, sid, "sensitivity", S.input_hash(inp), store.sha256(r),
                         {"drivers": driver_ids, "pct": pct or cfg.sensitivity_pct}, {"rows": len(r.get("rows", []))}, r)
    return {**r, "run_id": rid}


def two_way(tenant_id: str, s: sc.Scope, d1: str, d2: str, steps1: list[float], steps2: list[float], kpi: str,
            scenario_id: str | None = None) -> dict[str, Any]:
    sc.require_group(s)  # TS-P0-01: scenarios run on the group result
    if not s.can("fpa:scenario:preview"):
        raise _err(403, "ACCESS_DENIED", sc.denied("fpa:scenario:preview", "running a sensitivity"), permission="fpa:scenario:preview")
    if len(steps1) * len(steps2) > 121:
        raise _err(422, "MISSING_INPUT", "At most an 11 × 11 grid.")
    sid, inp = _scenario_input(tenant_id, scenario_id)
    r = _engine(SE.two_way, inp, d1, d2, steps1, steps2, kpi=kpi)
    with store.tx() as cur:
        rid = _store_run(cur, tenant_id, s, sid, "two_way", S.input_hash(inp), store.sha256(r),
                         {"d1": d1, "d2": d2, "steps1": steps1, "steps2": steps2, "kpi": kpi}, {"kpi": kpi}, r)
    return {**r, "run_id": rid}


def monte_carlo(tenant_id: str, s: sc.Scope, dists: dict[str, Any], corr: Any, iterations: int, seed: int | None,
                scenario_id: str | None = None) -> dict[str, Any]:
    """A seeded simulation — only with the distributions (and correlations) a person set here (M05-F03)."""
    sc.require_group(s)  # TS-P0-01: scenarios run on the group result
    if not s.can("fpa:scenario:preview"):
        raise _err(403, "ACCESS_DENIED", sc.denied("fpa:scenario:preview", "running a simulation"), permission="fpa:scenario:preview")
    cfg = settings.model(tenant_id).scenarios
    if iterations > cfg.max_monte_carlo_iterations:
        raise _err(422, "MISSING_INPUT", f"At most {cfg.max_monte_carlo_iterations} iterations (Admin setting).")
    bad = [d for d, v in (dists or {}).items() if (v or {}).get("kind") not in cfg.allowed_distributions]
    if bad:
        raise _err(422, "MISSING_INPUT", f"Distribution kind not allowed for: {', '.join(bad)}.")
    sid, inp = _scenario_input(tenant_id, scenario_id)
    seed = cfg.default_seed if seed is None else int(seed)
    r = _engine(MC.monte_carlo, inp, dists, corr, iterations=int(iterations), seed=seed)
    with store.tx() as cur:
        rid = _store_run(cur, tenant_id, s, sid, "montecarlo", S.input_hash(inp), r.get("result_hash") or store.sha256(r),
                         {"dists": dists, "corr": corr, "iterations": iterations, "seed": seed},
                         {k: r.get(k) for k in ("prob_cash_floor_breach", "breach_count", "iterations", "seed")
                          if k in r}, r)
    return {**r, "run_id": rid}


def optimise(tenant_id: str, s: sc.Scope, problem: dict[str, Any], scenario_id: str | None = None) -> dict[str, Any]:
    """The legacy compatibility endpoint (spec 02 §7.3): the same hardened kernel, its own grant
    (``fpa:optimization:solve``, OPT-R09), an explicit entity scope on every lever (OPT-R01). It runs on the current
    working plan, so its result is never decision-eligible: governed decisions use ``/api/optimization/v1`` on a
    pinned baseline (OPT-R10)."""
    if not s.can("fpa:optimization:solve"):
        raise _err(403, "ACCESS_DENIED", sc.denied("fpa:optimization:solve", "running an optimisation"),
                   permission="fpa:optimization:solve")
    if not s.all:
        raise _err(403, "GROUP_SCOPE_REQUIRED", "The cash-floor optimisation reads group figures and needs a "
                   "group-wide FP&A scope.")
    cfg = settings.model(tenant_id).scenarios
    problem = {**problem, "time_limit_s": min(float(problem.get("time_limit_s") or cfg.optimisation_time_limit_s),
                                              cfg.optimisation_time_limit_s)}
    variables = problem.get("variables") or {}
    if not isinstance(variables, dict) or any(not isinstance(v, dict) for v in variables.values()):
        raise _err(422, "MISSING_INPUT", "Each lever needs its settings (entities, bounds, mode). The legacy "
                   "optimiser dialog is retired: use the Optimization Inspector (Planning & Performance).")
    sid, inp = _scenario_input(tenant_id, scenario_id)
    known = {e.entity_id for e in inp.entities}
    for kind, spec in variables.items():
        ents = spec.get("entities")
        if not ents:
            raise _err(422, "SCOPE_REQUIRED", f"{kind}: name the entities explicitly (no all-entities default).")
        if set(ents) - known:
            raise _err(403, "SCOPE_DENIED", f"{kind}: an entity is outside the model or your scope.")
    r = _engine(OPT.optimize, inp, problem)
    r = {**r, "decision_eligible": False, "compatibility": "legacy endpoint on the current working plan; decisions "
         "use /api/optimization/v1 on a pinned baseline"}
    with store.tx() as cur:
        rid = _store_run(cur, tenant_id, s, sid, "optimize", S.input_hash(inp), r.get("run_id") or store.sha256(r), problem,
                         {"status": r.get("solution_status"), "outcome": r.get("outcome"),
                          "objective_value": r.get("objective_value")}, r)
    return {**r, "stored_run_id": rid}


def compare(tenant_id: str, s: sc.Scope, scenario_ids: list[str], objective: str = "ebitda") -> dict[str, Any]:
    """Saved scenarios against the working base, keyed by scenario id (two scenarios may share a name; spec 01
    SR-11). A scenario saved on another base than the one compared is listed under ``stale`` with its reason and left
    out of the ranking — never recomputed on a base it was not saved on."""
    sc.require_group(s)  # TS-P0-01: scenarios run on the group result
    pid, inp, res = _base(tenant_id, None)
    previews = {"base": _engine(SC.preview, inp, [], base_result=res)}
    labels = {"base": "Base"}
    stale: list[dict[str, Any]] = []
    for sid in scenario_ids[:6]:
        x = store.q("SELECT * FROM fpa_scenario WHERE tenant_id=%s AND id=%s", (tenant_id, sid), one=True)
        if not x:
            continue
        if x["base_hash"] != res.input_hash:
            stale.append({"scenario_id": sid, "name": x["name"], "reason": "saved on another base: rebase it first"})
            continue
        previews[sid] = _engine(SC.preview, inp, _deltas(x["deltas"], inp), base_result=res)
        labels[sid] = x["name"]
    ranking = _engine(SC.compare, previews, objective=objective)
    for r in ranking:
        r["scenario_id"], r["name"] = r["name"], labels[r["name"]]
    return {"objective": objective, "ranking": ranking, "labels": labels, "stale": stale,
            "series": {k: {m: p["adjusted"]["group"].get(m) for m in ("revenue", "ebitda", "closing_cash")}
                       for k, p in previews.items()}, "periods": inp.periods, "base_hash": res.input_hash}


# ----------------------------------------------------------------------------------------------- drivers


def drivers_view(tenant_id: str, s: sc.Scope) -> dict[str, Any]:
    pid = model.working_plan_id(tenant_id)
    reg = driver_register(tenant_id, pid)
    plan = store.q("SELECT * FROM fpa_plan WHERE tenant_id=%s AND id=%s", (tenant_id, pid), one=True) if pid else None
    since = (plan or {}).get("created_at")
    changes = store.q("SELECT * FROM fpa_driver_change WHERE tenant_id=%s AND plan_id=%s ORDER BY recorded_at DESC",
                      (tenant_id, pid)) if pid else []
    impact = sum(float((c.get("impact") or {}).get("ebitda_fy_delta") or 0.0) for c in changes)
    pending = len(changes) if (plan or {}).get("status") == "draft" else 0
    try:  # which drivers the planning engine reads (only those can be tested or shocked)
        inp = _base(tenant_id, pid)[1] if pid else None
    except HTTPException:
        inp = None
    sections: dict[str, list[dict[str, Any]]] = {}
    for d in reg:
        d["engine_linked"] = bool(inp and SC.driver_entities(inp, d["driver_id"]))
        sections.setdefault(d["section"], []).append(d)
    return {"plan": plan, "since": since, "sections": sections, "changes": changes[:50],
            "tiles": [
                {"id": "active", "label": "Active drivers", "value": len(reg), "unit": "count",
                 "basis": "Drivers in the register with status active"},
                {"id": "changed", "label": "Changed assumptions", "value": len(changes), "unit": "count",
                 "basis": f"Driver changes recorded in {(plan or {}).get('name', 'the working version')}"},
                {"id": "impact", "label": "Financial impact", "value": impact if s.all else None, "unit": "currency",
                 "basis": "Sum of the recorded changes' EBITDA effect over the horizon, each measured when recorded"
                 if s.all else sc.GROUP_ONLY},
                {"id": "pending", "label": "Pending reviews", "value": pending, "unit": "count",
                 "basis": "Recorded changes in a draft version not yet released in a forecast cycle (W02 G4)"},
            ]}


def driver_test(tenant_id: str, s: sc.Scope, driver_id: str, entity_id: str | None, period_from: str,
                value: float) -> dict[str, Any]:
    """Current plan / adjusted plan / difference in P&L, balance sheet, cash and ratios per month."""
    pv = preview(tenant_id, s, [{"driver_id": driver_id, "entity_id": entity_id, "period_from": period_from,
                                 "new_value": value, "reason": "driver test"}])
    return pv


def _working_draft(cur: Any, tenant_id: str, s: sc.Scope) -> str:
    """The draft forecast version changes are recorded in; from a released outlook a new draft is started (copy)."""
    d = store.row(cur.execute("SELECT id FROM fpa_plan WHERE tenant_id=%s AND kind='forecast' AND status='draft' "
                              "ORDER BY created_at DESC LIMIT 1", (tenant_id,)).fetchone())
    if d:
        return d["id"]
    base = model.working_plan_id(tenant_id)
    if not base:
        raise _err(409, "MISSING_INPUT", "No forecast version to change.")
    b = store.row(cur.execute("SELECT * FROM fpa_plan WHERE tenant_id=%s AND id=%s", (tenant_id, base)).fetchone())
    pid = store.next_id(cur, tenant_id, "fpa_plan", "plan")
    cur.execute("INSERT INTO fpa_plan (tenant_id, id, kind, fiscal_year, name, status, cutoff, base_plan_id, created_by) "
                "VALUES (%s,%s,'forecast',%s,%s,'draft',%s,%s,%s)",
                (tenant_id, pid, b["fiscal_year"], f"{b['name']} — working draft", b["cutoff"], base, s.user_id))
    for t, cols in (("fpa_driver_value", "driver_id, entity_id, period, value"),
                    ("fpa_workforce_plan", "entity_id, bu_id, department, period, hires, exits, transfers_in, "
                                           "transfers_out, cost_per_fte_month, benefits_pct, bonus_pct"),
                    ("fpa_capex_plan", "entity_id, period, project, amount")):
        cur.execute(f"INSERT INTO {t} (tenant_id, plan_id, {cols}) SELECT tenant_id, %s, {cols} FROM {t} "  # noqa: S608
                    "WHERE tenant_id=%s AND plan_id=%s", (pid, tenant_id, base))
    return pid


def driver_record(tenant_id: str, s: sc.Scope, driver_id: str, entity_id: str, period_from: str, value: float,
                  reason: str, expected_base_hash: str | None = None) -> dict[str, Any]:
    """Record a driver change in the working version: old and new value, reason, person, measured impact."""
    if not s.can("fpa:driver:record"):
        raise _err(403, "ACCESS_DENIED", sc.denied("fpa:driver:record", "recording a driver change"), permission="fpa:driver:record")
    if len((reason or "").strip()) < 10:
        raise _err(422, "MISSING_INPUT", "Give a reason of at least 10 characters.")
    d = store.q("SELECT * FROM fpa_driver WHERE tenant_id=%s AND driver_id=%s AND entity_id=%s", (tenant_id, driver_id,
                entity_id or "*"), one=True) or store.q(
        "SELECT * FROM fpa_driver WHERE tenant_id=%s AND driver_id=%s AND entity_id='*'", (tenant_id, driver_id), one=True)
    if not d:
        raise _err(404, "NOT_FOUND", "No such driver in the register.")
    if d.get("min_value") is not None and value < d["min_value"] or d.get("max_value") is not None and value > d["max_value"]:
        raise _err(422, "MISSING_INPUT", f"{value} is outside the driver's valid range "
                                         f"{d.get('min_value')}–{d.get('max_value')} {d['unit']}.")
    cut = data.cutoff(tenant_id)
    if cut and period_from <= cut:
        raise _err(422, "HARD_CONTROL_FAILED", f"{period_from} is a closed month: closed actuals never change.")
    pid0, inp, res = _base(tenant_id, None)
    if expected_base_hash and expected_base_hash != res.input_hash:
        raise _err(409, "STALE_VERSION", "The plan changed since you tested this value: test it again.")
    pv = _engine(SC.preview, inp, _deltas([{"driver_id": driver_id, "entity_id": entity_id if entity_id != "*" else None,
                                            "period_from": period_from, "new_value": value}], inp), base_result=res)
    k = pv["kpis"]
    impact = {"ebitda_fy_delta": (k["ebitda_fy"]["adjusted"] or 0) - (k["ebitda_fy"]["baseline"] or 0),
              "closing_cash_end_delta": (k["closing_cash_end"]["adjusted"] or 0) - (k["closing_cash_end"]["baseline"] or 0),
              "result_hash": pv["result_hash"]}
    with store.tx() as cur:
        pid = _working_draft(cur, tenant_id, s)
        ent_rows = [entity_id] if entity_id and entity_id != "*" else [r["entity_id"] for r in cur.execute(
            "SELECT DISTINCT entity_id FROM fpa_driver_value WHERE tenant_id=%s AND plan_id=%s AND driver_id=%s",
            (tenant_id, pid, driver_id)).fetchall()]
        old = cur.execute("SELECT value FROM fpa_driver_value WHERE tenant_id=%s AND plan_id=%s AND driver_id=%s AND period=%s "
                          "AND entity_id = ANY(%s) LIMIT 1", (tenant_id, pid, driver_id, period_from, ent_rows)).fetchone()
        n = cur.execute("UPDATE fpa_driver_value SET value=%s WHERE tenant_id=%s AND plan_id=%s AND driver_id=%s "
                        "AND entity_id = ANY(%s) AND period >= %s", (value, tenant_id, pid, driver_id, ent_rows,
                                                                    period_from)).rowcount
        cur.execute("INSERT INTO fpa_driver_change (tenant_id, plan_id, driver_id, entity_id, period_from, old_value, new_value, "
                    "reason, actor, impact, input_hash) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (tenant_id, pid, driver_id, entity_id or "*", period_from, (old or {}).get("value"), value,
                     reason.strip(), s.user_id, store.j(impact), res.input_hash))
        store.event(cur, tenant_id, "fpa_driver_recorded", actor_type="human", actor_id=s.user_id,
                    correlation_id=f"fpa-plan:{pid}", reason=reason.strip()[:300], origin_service="fpa",
                    payload={"plan": pid, "driver": driver_id, "entity": entity_id or "*", "from": period_from,
                             "old": (old or {}).get("value"), "new": value, "rows": n, "impact": impact})
    model.clear(tenant_id)
    return {"plan_id": pid, "rows": n, "impact": impact}
