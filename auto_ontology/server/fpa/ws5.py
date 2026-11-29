"""WS5 · Forecast / Latest Estimate — what each of the workspace's six screens shows (M6 FF-FF-09).

Each step of the WS5 template (``WS05_forecast_latest_estimate.yaml``) gets a read view built from the three-statement
engine — the same plan, run and checks the forecast screen and the Chief of Staff read — for the person's FP&A scope:
group figures need a group-wide scope; a budget owner sees their own entities. The views only read: the steps' own
forms, the reforecast decision (D5) and the CFO's approval (G1) stay in Work, with the W02 controls.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from . import data, model, predictive_link, scope as sc, store

STEPS = ("roll", "drivers", "owner", "bridge", "trigger", "publish")
#: a full reforecast is advised when group EBITDA over the horizon moves more than this share from the released outlook
REFORECAST_EBITDA_PCT = 5.0
KPIS = ("revenue_fy", "ebitda_fy", "net_profit_fy", "closing_cash_end", "min_closing_cash")


def _kpis(res: Any, entity: str | None = None) -> dict[str, float | None]:
    k = model.kpis(res, entity)
    return {n: k.get(n) for n in KPIS}


def _released_before(tenant_id: str, working_id: str) -> dict[str, Any] | None:
    return store.q("SELECT id, name, status, fiscal_year, published_at FROM fpa_plan WHERE tenant_id=%s AND "
                   "kind='forecast' AND status IN ('published','superseded') AND id<>%s "
                   "ORDER BY coalesce(published_at, created_at) DESC LIMIT 1", (tenant_id, working_id), one=True)


def view(tenant_id: str, s: sc.Scope, step: str, process_id: str | None = None) -> dict[str, Any]:
    if step not in STEPS:
        raise HTTPException(404, {"code": "NOT_FOUND", "message": f"No WS5 screen {step}."})
    choice = model.plan_choice(tenant_id)
    ws = store.q("SELECT artifact FROM fpa_workspace WHERE tenant_id=%s AND process_id=%s", (tenant_id, process_id),
                 one=True) if process_id else None
    art = (ws or {}).get("artifact") or {}
    if art.get("kind") == "forecast_plan" and art.get("ref"):  # the workspace's own forecast version
        choice = {"plan_id": art["ref"], "reason": "this workspace's forecast version"}
    if not choice["plan_id"]:
        return {"step": step, "needs": "No forecast version yet: start one in Planning → Forecast."}
    inp, res = model.run(tenant_id, choice["plan_id"])
    st = model.status(inp, res)
    comp = (data.read(tenant_id, "company") or [{}])[0]
    scale = str(comp.get("amount_scale") or "units").lower()
    unit = {"currency": comp.get("reporting_currency"), "scale": scale,
            "divisor": 1e6 if scale.startswith("million") else 1e3 if scale.startswith("thousand") else 1.0}
    head = {"step": step, "plan": choice, "cutoff": inp.cutoff, "periods": inp.periods, "input_hash": res.input_hash,
            "status": st, "unit": unit}
    if s.all and st["status"] != "FAILED_CONTROL":  # B-05: is the forward EBITDA shown the certified outlook's?
        from auto_ontology.server.brain import consistency  # noqa: PLC0415

        head["brain"] = consistency.released_outlook(tenant_id, s.user_id, choice["plan_id"], res.input_hash,
                                                     model.kpis(res).get("ebitda_fy"), list(inp.periods)).model_dump()
    h = data.hierarchy(tenant_id)
    mine = s.allowed_entities(h)
    if step == "owner":  # a budget owner's own entities, side by side
        rows = [{"entity_id": e, "name": (h["entities"].get(e) or {}).get("name") or e,
                 "kpis": None if st["status"] == "FAILED_CONTROL" else _kpis(res, e)} for e in mine]
        return {**head, "entities": rows,
                "note": None if rows else "The plan is calculated per legal entity, and your FP&A scope is a business "
                "unit or cost centre: give your input in the step's form; your entity's figures are not shown."}
    sc.require_group(s)  # every other screen reads the group plan (TS-P0-01)
    failed = st["status"] == "FAILED_CONTROL"
    if step == "roll":
        act = res.actuals.get("group", {})
        months = sorted(act)[-6:]
        return {**head, "actual_months": [{"period": p, "revenue": act[p].get("revenue"), "ebitda": _ebitda(act[p])}
                                          for p in months],
                "kpis": None if failed else _kpis(res)}
    if step == "drivers":
        from . import scenarios  # noqa: PLC0415

        dv = scenarios.drivers_view(tenant_id, s)
        return {**head, "predictive_link": predictive_link.link_of(tenant_id, choice["plan_id"]),
                "tiles": dv["tiles"],
                "changes": [{**c, "actor_name": predictive_link._name(tenant_id, c["actor"])} for c in dv["changes"][:12]],
                "drivers": [d for sec in dv["sections"].values() for d in sec if d.get("engine_linked")][:24]}
    if step in ("bridge", "trigger"):
        prev = _released_before(tenant_id, choice["plan_id"])
        now = None if failed else _kpis(res)
        if not prev:
            out = {**head, "previous": None, "kpis": now,
                   "note": "No earlier released outlook: this is the first forecast, nothing to bridge from."}
        else:
            pinp, pres = model.run(tenant_id, prev["id"])
            was = _kpis(pres)
            out = {**head, "previous": {**prev, "cutoff": pinp.cutoff, "input_hash": pres.input_hash}, "kpis": now,
                   "movements": [{"kpi": n, "previous": was[n], "current": (now or {}).get(n),
                                  "change": None if now is None or was[n] is None or now.get(n) is None
                                  else now[n] - was[n]} for n in KPIS]}
        if step == "trigger":
            out["advice"] = _advice(out, failed)
        return out
    # publish: what the CFO's approval (G1) rests on
    ok, code, detail = predictive_link.check(tenant_id, choice["plan_id"])
    return {**head, "checks": res.checks, "predictive_input": {"ok": ok, "code": code, "detail": detail},
            "ready": not failed and st["status"] == "VERIFIED" and ok}


def _ebitda(v: dict[str, float]) -> float | None:
    """A closed month's EBITDA the engine's way (signed lines: revenue + cost of sales + personnel + other opex); None
    when one of them is missing, never a partial sum."""
    parts = [v.get(k) for k in ("revenue", "cogs", "personnel", "other_opex")]
    return None if any(x is None for x in parts) else sum(parts)  # type: ignore[arg-type]


def _advice(out: dict[str, Any], failed: bool) -> dict[str, Any]:
    """The reforecast advice (D5 stays the Head of FP&A's decision): full reforecast when a check failed or group
    EBITDA moved more than ``REFORECAST_EBITDA_PCT`` % from the last released outlook."""
    if failed:
        return {"full_reforecast": True, "why": "An engine check failed: the drivers need another pass."}
    mv = next((m for m in out.get("movements") or [] if m["kpi"] == "ebitda_fy"), None)
    if not mv or mv["previous"] in (None, 0) or mv["current"] is None:
        return {"full_reforecast": False, "why": "No earlier released outlook to compare with: roll forward."}
    pct = (mv["current"] - mv["previous"]) / abs(mv["previous"]) * 100
    return {"full_reforecast": abs(pct) > REFORECAST_EBITDA_PCT, "ebitda_change_pct": round(pct, 2),
            "rule": f"full reforecast above ±{REFORECAST_EBITDA_PCT:g}% EBITDA change",
            "why": f"Group EBITDA moved {pct:+.1f}% from the last released outlook."}
