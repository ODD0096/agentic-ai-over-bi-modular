"""Actuals & Variance (spec v2.0 D4, L6, W04).

Closed actuals (immutable: a correction is a new source vintage in the warehouse) against the approved budget of the
year and last year, per month and year to date, by business unit and line. Material variances (Admin materiality:
percentage AND absolute) become variance cases with an owner — the business unit's owner in the ERP master data — and
an explanation. Calculated contributions (by line, by business unit) are kept apart from explanations, which are
people's statements; a price/volume/mix split is shown only where budgeted volumes and prices exist.

Review (static, 2026-11-20 16:55 UTC): docs/reviews/2026-11-20T1655Z-variance-engine-review.md
This review is an OPEN backlog, not proof that the findings have been fixed or runtime-tested.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from fastapi import HTTPException

from modules.budgeting_fpa.engine import budget as B

from . import data, plans, scope as sc, settings, store

LINES = ("revenue", "cogs", "personnel", "other_opex")
# how a line, a month and a case state read on a screen ("COGS", "Oct 2026", "Open"): labels only, never a key
LINE_NAMES = {"revenue": "Revenue", "cogs": "COGS", "personnel": "Personnel", "other_opex": "Other opex"}
STATE_NAMES = {"open": "Open", "explained": "Explained", "reviewed": "Reviewed", "closed": "Closed"}
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def line_name(line: str) -> str:
    return LINE_NAMES.get(line) or str(line).replace("_", " ").capitalize()


def month_name(period: str) -> str:
    """'2026-10' → 'Oct 2026' (a period that is not a month is returned as it is)."""
    try:
        return f"{_MONTHS[int(period[5:7]) - 1]} {period[:4]}"
    except (ValueError, IndexError, TypeError):
        return str(period)


def state_name(state: str) -> str:
    return STATE_NAMES.get(state) or str(state).replace("_", " ").capitalize()


def _err(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message})


def _agg(rows: list[dict[str, Any]], key: str = "amount") -> dict[tuple[str, str, str], float]:
    out: dict[tuple[str, str, str], float] = {}
    for r in rows:
        k = (r["period"], r["bu_id"], r["line"])
        out[k] = out.get(k, 0.0) + float(r[key])
    return out


def _materiality(tenant_id: str) -> tuple[float, float]:
    g = settings.model(tenant_id).general
    return g.materiality_pct, float(g.materiality_abs or 0.0)


def refresh_cases(tenant_id: str, period: str) -> int:
    """Open a variance case for every material month variance of a business unit and line (idempotent; never
    overwrites an explanation)."""
    fy = int(period[:4])
    plan = plans.budget_for_year(tenant_id, fy, ("approved", "published"))
    if not plan:
        return 0
    act = _agg([r for r in data.read(tenant_id, "pl_actual") if r["period"] == period and r["line"] in LINES])
    bud = _agg([r for r in plans.lines(tenant_id, plan["id"]) if r["period"] == period and r["line"] in LINES])
    pct, abs_ = _materiality(tenant_id)
    h = data.hierarchy(tenant_id)
    n = 0
    with store.tx() as cur:
        for key in sorted(set(act) | set(bud)):
            _, bu, line = key
            a, b = act.get(key, 0.0), bud.get(key, 0.0)
            var = a - b  # effect on profit: positive is favourable for every line
            material, _why = B.materiality(var, b, pct, abs_)
            if not material:
                continue
            ent = (h["bus"].get(bu) or {}).get("entity_id")
            owner = (h["bus"].get(bu) or {}).get("owner_email")
            n += cur.execute("INSERT INTO fpa_variance_case (tenant_id, id, period, entity_id, bu_id, line, actual, budget, "
                             "variance, material, state, owner_email) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,true,'open',%s) "
                             "ON CONFLICT (tenant_id, id) DO NOTHING",
                             (tenant_id, f"vc-{period}-{bu}-{line}", period, ent, bu, line, Decimal(str(a)).quantize(Decimal("0.01")),
                              Decimal(str(b)).quantize(Decimal("0.01")), Decimal(str(var)).quantize(Decimal("0.01")),
                              owner)).rowcount
    return n


def view(tenant_id: str, s: sc.Scope, period: str | None = None) -> dict[str, Any]:
    cut = data.cutoff(tenant_id)
    period = period or cut
    if not data.is_period(period) or (cut and period > cut):
        raise _err(422, "MISSING_INPUT", f"Choose a closed month (up to {cut}).")
    refresh_cases(tenant_id, period)
    fy = int(period[:4])
    h = data.hierarchy(tenant_id)
    plan = plans.budget_for_year(tenant_id, fy, ("approved", "published"))
    pl = s.filter([r for r in data.read(tenant_id, "pl_actual") if r["line"] in LINES], h)
    bl = s.filter([r for r in plans.lines(tenant_id, plan["id"]) if r["line"] in LINES], h) if plan else []
    months = [f"{fy}-{m:02d}" for m in range(1, int(period[5:7]) + 1)]
    ly = [f"{fy - 1}-{m:02d}" for m in range(1, int(period[5:7]) + 1)]

    def series(rows: list[dict[str, Any]], ms: list[str], line: str | None) -> list[float]:
        return [sum(float(r["amount"]) for r in rows if r["period"] == m and (line is None or r["line"] == line)) for m in ms]

    out_series = {}
    for name, line in (("revenue", "revenue"), ("ebitda", None)):
        out_series[name] = {"periods": months, "actual": series(pl, months, line), "budget": series(bl, months, line),
                            "last_year": series(pl, ly, line)}
    ytd_a = sum(out_series["ebitda"]["actual"])
    ytd_b = sum(out_series["ebitda"]["budget"])
    rev_a = sum(out_series["revenue"]["actual"])
    by_bu: dict[str, dict[str, float]] = {}
    for r in pl:
        if r["period"] in months:
            by_bu.setdefault(r["bu_id"], {}).setdefault(r["line"], 0.0)
            by_bu[r["bu_id"]][r["line"]] += float(r["amount"])
    bud_bu: dict[str, dict[str, float]] = {}
    for r in bl:
        if r["period"] in months:
            bud_bu.setdefault(r["bu_id"], {}).setdefault(r["line"], 0.0)
            bud_bu[r["bu_id"]][r["line"]] += float(r["amount"])
    bridge = [{"label": "Budget EBITDA YTD", "amount": ytd_b, "kind": "start"}]
    for line in LINES:
        d = sum(v.get(line, 0.0) for v in by_bu.values()) - sum(v.get(line, 0.0) for v in bud_bu.values())
        bridge.append({"label": line_name(line), "amount": d, "kind": "delta"})
    bridge.append({"label": "Actual EBITDA YTD", "amount": ytd_a, "kind": "end"})
    cases = [c for c in store.q("SELECT * FROM fpa_variance_case WHERE tenant_id=%s AND period=%s ORDER BY abs(variance) DESC",
                                (tenant_id, period)) if s.allows(c["entity_id"], c["bu_id"], h=h)]
    open_ = [c for c in cases if c["state"] == "open"]
    bs_ok = []
    for e in s.allowed_entities(h):
        a = sum(float(r["balance"]) for r in data.read(tenant_id, "bs_balance")
                if r["period"] == period and r["entity_id"] == e and r["line"] in data.ASSETS)
        le = sum(float(r["balance"]) for r in data.read(tenant_id, "bs_balance")
                 if r["period"] == period and r["entity_id"] == e and r["line"] not in data.ASSETS)
        bs_ok.append(abs(a - le) <= 0.01)
    names = {b: v.get("bu_name", b) for b, v in h["bus"].items()}
    who = plans._names_by_email(tenant_id)  # labels only: the owner's name, never the e-mail on a screen
    return {
        "period": period, "fiscal_year": fy, "cutoff": cut, "plan": plan,
        "needs": None if plan else f"No approved budget for {fy}: variances need one.",
        "tiles": [
            {"id": "actuals", "label": "Actuals", "value": rev_a, "unit": "currency",
             "basis": f"Revenue booked {months[0]} to {period} (closed months)"},
            {"id": "variance", "label": "Budget variance", "value": ytd_a - ytd_b if plan else None, "unit": "currency",
             "basis": "EBITDA year to date: actual − budget (positive is favourable)"},
            {"id": "open_explanations", "label": "Open explanations", "value": len(open_), "unit": "count",
             "basis": f"Material variances of {period} without an explanation, of {len(cases)}"},
            {"id": "reconciliation", "label": "Reconciliation status",
             "value": f"{sum(bs_ok)} of {len(bs_ok)}", "unit": "text",
             "basis": f"Entities whose balance sheet balances at {period}"},
        ],
        "series": out_series, "bridge": bridge,
        "bridge_note": "Calculated contributions by line (actual − budget, effect on profit). A price/volume/mix split "
                       "needs budgeted volumes and prices, which this budget does not hold.",
        "by_bu": [{"bu_id": b, "bu_name": names.get(b, b), "actual": v,
                   "budget": bud_bu.get(b, {}), "ebitda_actual": sum(v.values()),
                   "ebitda_budget": sum(bud_bu.get(b, {}).values())} for b, v in sorted(by_bu.items())],
        "cases": [{**c, "bu_name": names.get(c["bu_id"], c["bu_id"]),
                   "entity_name": (h["entities"].get(c["entity_id"]) or {}).get("entity_name") or c["entity_id"],
                   "owner_name": who.get((c.get("owner_email") or "").lower()),
                   "line_label": line_name(c["line"]), "period_label": month_name(c["period"]),
                   "state_label": state_name(c["state"])} for c in cases],
        "materiality": dict(zip(("pct", "abs"), _materiality(tenant_id))),
    }


def explain(tenant_id: str, s: sc.Scope, case_id: str, text: str, expected_version: int) -> dict[str, Any]:
    """The owner (or FP&A) explains a material variance; the explanation is a person's statement."""
    if not s.can("fpa:variance:explain"):
        raise _err(403, "ACCESS_DENIED", sc.denied("fpa:variance:explain", "explaining a variance"))
    text = (text or "").strip()
    if len(text) < 20:
        raise _err(422, "MISSING_INPUT", "Write an explanation of at least 20 characters.")
    c = store.q("SELECT * FROM fpa_variance_case WHERE tenant_id=%s AND id=%s", (tenant_id, case_id), one=True)
    if not c or not s.allows(c["entity_id"], c["bu_id"], h=data.hierarchy(tenant_id)):
        raise _err(404, "NOT_FOUND", "No such variance case.")
    with store.tx() as cur:
        n = cur.execute("UPDATE fpa_variance_case SET explanation=%s, state='explained', updated_at=now(), version=version+1 "
                        "WHERE tenant_id=%s AND id=%s AND version=%s", (text[:4000], tenant_id, case_id, expected_version)).rowcount
        if not n:
            raise _err(409, "STALE_VERSION", "Someone changed this case since you opened it.")
        store.event(cur, tenant_id, "fpa_variance_explained", actor_type="human", actor_id=s.user_id,
                    correlation_id=f"fpa-variance:{case_id}", origin_service="fpa", payload={"case": case_id})
    return store.q("SELECT * FROM fpa_variance_case WHERE tenant_id=%s AND id=%s", (tenant_id, case_id), one=True)
