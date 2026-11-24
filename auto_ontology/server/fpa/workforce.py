"""Planning → Workforce (spec v2.0 D2.4, W06; FIN-05).

FTE movements per department and month (opening, hires, exits, transfers, closing) from the headcount actuals and the
working version's workforce plan, rolled forward by ``engine.workforce``; personnel cost and its cash timing per
entity from the statements engine (``engine.statements``: salary + benefits + bonus accrual, bonus paid in its month).
Finance sees aggregates only; position detail with salaries is for HR (``fpa:hr:detail``).
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from modules.budgeting_fpa.engine import workforce as WF

from . import data, model, scope as sc, store


def _err(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message})


def view(tenant_id: str, s: sc.Scope) -> dict[str, Any]:
    pid = model.working_plan_id(tenant_id)
    if not pid:
        return {"needs": "No forecast version with a workforce plan yet.", "tiles": [], "departments": []}
    inp, res = model.run(tenant_id, pid)
    h = data.hierarchy(tenant_id)
    cut = inp.cutoff
    ents = s.allowed_entities(h)
    opening: dict[str, float] = {}
    hist: dict[str, dict[str, Any]] = {}
    for r in data.read(tenant_id, "headcount_monthly"):
        if not s.allows(r["entity_id"], r["bu_id"], h=h):
            continue
        dept = f"{r['bu_id']}|{r['department']}"
        if r["period"] == cut:
            opening[dept] = opening.get(dept, 0.0) + float(r["closing_fte"])
        hist.setdefault(dept, {})[r["period"]] = {k: float(r[k]) for k in ("opening_fte", "hires", "exits", "transfers_in",
                                                                           "transfers_out", "closing_fte")}
    plan: dict[str, dict[str, dict[str, float]]] = {}
    for r in store.q("SELECT * FROM fpa_workforce_plan WHERE tenant_id=%s AND plan_id=%s", (tenant_id, pid)):
        if s.allows(r["entity_id"], r["bu_id"], h=h):
            plan.setdefault(f"{r['bu_id']}|{r['department']}", {})[r["period"]] = {k: r[k] for k in WF.MOVES}
    try:
        roll = WF.rollforward(opening, plan, inp.periods)
    except WF.WorkforceError as exc:
        raise _err(422, "MISSING_INPUT", str(exc)) from exc
    lines = res.group if s.all else None
    ent_lines = {e: res.entities[e] for e in ents if e in res.entities}

    def tot(line: str, periods: list[str]) -> float:
        src = [lines] if lines is not None else list(ent_lines.values())
        return sum(float(x[line][p] or 0.0) for x in src for p in periods)

    opening_fte = sum(opening.values())
    closing_fte = sum(rows[-1]["closing_fte"] for rows in roll.values()) if roll else 0.0
    cost = -tot("personnel", inp.periods)
    revenue = tot("revenue", inp.periods)
    avg = tot("avg_fte", inp.periods) / len(inp.periods) if inp.periods else 0.0
    depts = []
    for dept, rows in sorted(roll.items()):
        bu, name = dept.split("|", 1)
        depts.append({"bu_id": bu, "bu_name": (h["bus"].get(bu) or {}).get("bu_name", bu), "department": name,
                      "actual": dict(sorted(hist.get(dept, {}).items())[-6:]), "plan": rows})
    return {
        "plan_id": pid, "cutoff": cut, "periods": inp.periods, "input_hash": res.input_hash,
        "tiles": [
            {"id": "opening_fte", "label": "Opening FTE", "value": opening_fte, "unit": "fte",
             "basis": f"Closing headcount at {cut} (HR aggregates)"},
            {"id": "closing_fte", "label": "Closing FTE", "value": closing_fte, "unit": "fte",
             "basis": f"Opening + hires − exits + transfers, rolled to {inp.periods[-1]}"},
            {"id": "personnel_costs", "label": "Personnel costs", "value": cost, "unit": "currency",
             "basis": f"Salary + benefits + bonus accrual over {inp.periods[0]}–{inp.periods[-1]} (engine)"},
            {"id": "revenue_per_fte", "label": "Revenue per FTE", "value": (revenue / avg) if avg else None,
             "unit": "currency", "basis": "Forward revenue ÷ average FTE over the horizon"},
        ],
        "entities": {e: {k: ent_lines[e].get(k) for k in ("opening_fte", "hires", "exits", "closing_fte", "avg_fte",
                                                          "salary_cost", "benefits_cost", "bonus_accrual", "bonus_paid",
                                                          "personnel_cost")} for e in ent_lines},
        "departments": depts, "check": WF.check(roll),
        "positions": data.positions_aggregate(tenant_id) if s.all or s.entities else [],
        "hr_detail_allowed": "fpa:hr:detail" in s.perms,
    }


def positions_detail(tenant_id: str, s: sc.Scope) -> list[dict[str, Any]]:
    sc.require_hr(s)
    h = data.hierarchy(tenant_id)
    return [p for p in data.hr_positions(tenant_id) if s.allows(p["entity_id"], p["bu_id"], h=h)]


def plan_hire(tenant_id: str, s: sc.Scope, entity_id: str, bu_id: str, department: str, period: str, fte: float,
              reason: str) -> dict[str, Any]:
    """Add hires to the working draft's workforce plan (HR or FP&A); the cost follows from the engine."""
    if not ({"fpa:workforce:edit", "fpa:plan:edit"} & s.perms):
        raise _err(403, "ACCESS_DENIED", sc.denied("fpa:workforce:edit", "planning a hire"))
    if not s.allows(entity_id, bu_id, h=data.hierarchy(tenant_id)):
        raise _err(403, "ACCESS_DENIED", "That unit is outside your scope.")
    if not 0 < fte <= 500:
        raise _err(422, "MISSING_INPUT", "Between 0 and 500 FTE.")
    if len((reason or "").strip()) < 10:
        raise _err(422, "MISSING_INPUT", "Give a reason of at least 10 characters.")
    cut = data.cutoff(tenant_id)
    if cut and period <= cut:
        raise _err(422, "HARD_CONTROL_FAILED", f"{period} is a closed month.")
    from .scenarios import _working_draft  # noqa: PLC0415

    with store.tx() as cur:
        pid = _working_draft(cur, tenant_id, s)
        n = cur.execute("UPDATE fpa_workforce_plan SET hires = hires + %s WHERE tenant_id=%s AND plan_id=%s AND entity_id=%s "
                        "AND bu_id=%s AND department=%s AND period=%s",
                        (fte, tenant_id, pid, entity_id, bu_id, department, period)).rowcount
        if not n:
            raise _err(404, "NOT_FOUND", "No workforce plan row for that department and month.")
        store.event(cur, tenant_id, "fpa_hire_planned", actor_type="human", actor_id=s.user_id,
                    correlation_id=f"fpa-plan:{pid}", reason=reason.strip()[:300], origin_service="fpa",
                    payload={"plan": pid, "entity": entity_id, "bu": bu_id, "department": department, "period": period,
                             "fte": fte})
    model.clear(tenant_id)
    return {"plan_id": pid, "added_fte": fte}
