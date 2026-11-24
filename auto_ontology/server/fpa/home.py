"""The FP&A blocks of the Home cockpit (spec v2.0 C4): prioritization tiles, open variances by unit, the business unit
in focus, four insight cards and the FP&A Head's approval queue — each computed from the same rows and the same scope
as the dashboards they open, with the rule that flags it stated on its face. Nothing here is model output, so nothing
carries the "AI" label; "Ask the agent" hands the question to the Chief of Staff.
"""

from __future__ import annotations

from typing import Any

from . import data, forecast, overview, plans, scope as sc, settings, store, variance


def _prev(period: str) -> str:
    y, m = int(period[:4]), int(period[5:7]) - 1
    return f"{y - 1}-12" if m == 0 else f"{y}-{m:02d}"


_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_SYMBOL = {"EUR": "€", "USD": "$", "GBP": "£", "JPY": "¥"}


def _month(period: str) -> str:
    """A period as people read it: "Oct 2026"."""
    p = str(period)
    return f"{_MONTHS[int(p[5:7]) - 1]} {p[:4]}" if len(p) >= 7 and p[4] == "-" and p[5:7].isdigit() else p


def _day(v: object) -> str:
    """A due date as people read it: "8 Nov 2026" (anything that is not a date as sent)."""
    p = str(v or "")[:10]
    if len(p) == 10 and p[4] == "-" and p[7] == "-" and p[5:7].isdigit() and p[8:10].isdigit():
        return f"{int(p[8:10])} {_MONTHS[int(p[5:7]) - 1]} {p[:4]}"
    return str(v or "")


def _ytd_months(period: str) -> str:
    """The year-to-date months of a close as people read them: "Jan–Oct 2026" (or "Jan 2026" in January)."""
    y, m = period[:4], int(period[5:7])
    return f"Jan {y}" if m == 1 else f"Jan–{_MONTHS[m - 1]} {y}"


def _money(v: float, currency: str | None, sign: bool = False) -> str:
    """A money figure with its currency and scale on its face, as the screens show it: "€2.3M", "AED 106.8B"."""
    cur = (currency or "").upper()
    sym = _SYMBOL.get(cur, f"{cur}\u2009" if cur else "")
    a = abs(v)
    div, suf = next(((d, x) for d, x in ((1e9, "B"), (1e6, "M"), (1e3, "K")) if a >= d), (1, ""))
    body = f"{a / div:,.1f}{suf}" if div > 1 else f"{a:,.0f}"
    pre = "−" if v < 0 and body.strip("0.,KMB") else ("+" if sign and v > 0 else "")
    return f"{pre}{sym}{body}"


def cockpit(tenant_id: str, user_id: str) -> dict[str, Any] | None:
    t = sc.tenant_of(tenant_id)
    from auto_ontology.server.fpa import ledger  # noqa: PLC0415

    if not t.has_module(sc.MODULE) or not ledger.on(tenant_id):
        return None
    s = sc.of(tenant_id, user_id)
    if "fpa:read" not in s.perms or s.empty:
        return None
    try:
        cut = data.cutoff(tenant_id)
        h = data.hierarchy(tenant_id)
        co = data.company(tenant_id)
    except data.NeedsSetup as exc:
        return {"needs": str(exc)}
    money = {"currency": co.get("reporting_currency"), "scale": co.get("amount_scale")}
    names = {b: v.get("bu_name", b) for b, v in h["bus"].items()}
    variance.refresh_cases(tenant_id, cut)
    variance.refresh_cases(tenant_id, _prev(cut))

    def open_cases(period: str) -> list[dict[str, Any]]:
        return [c for c in store.q("SELECT * FROM fpa_variance_case WHERE tenant_id=%s AND period=%s AND material "
                                   "AND state='open'", (tenant_id, period)) if s.allows(c["entity_id"], c["bu_id"], h=h)]

    now, before = open_cases(cut), open_cases(_prev(cut))
    fy = int(cut[:4]) + 1
    draft = plans.budget_for_year(tenant_id, fy, ("draft", "submitted"))
    subs = [x for x in (store.q("SELECT * FROM fpa_submission WHERE tenant_id=%s AND plan_id=%s", (tenant_id, draft["id"]))
                        if draft else []) if s.allows(bu_id=x["bu_id"], h=h)]
    outstanding = [x for x in subs if x["state"] not in ("submitted", "accepted")]
    prioritization = [
        {"id": "variances", "label": "Material variances open", "value": len(now), "previous": len(before),
         "trend": len(now) - len(before), "scope": f"{_month(cut)} close", "link": "/dashboards/actuals-variance",
         "rule": f"Variances of the {_month(cut)} close that are material (≥ {settings.model(tenant_id).general.materiality_pct}% and the "
                 "absolute threshold) and not explained; compared with the month before"},
        {"id": "submissions", "label": "Submissions outstanding", "value": len(outstanding), "previous": None,
         "trend": None, "scope": f"FY{fy} budget", "link": "/dashboards/planning?tab=budget",
         "rule": f"Business units whose FY{fy} submission is not submitted or accepted, of {len(subs)}"},
    ]
    by_bu: dict[str, dict[str, Any]] = {}
    for c in now:
        b = by_bu.setdefault(c["bu_id"], {"bu_id": c["bu_id"], "bu_name": names.get(c["bu_id"], c["bu_id"]), "count": 0,
                                          "amount": 0.0})
        b["count"] += 1
        b["amount"] += abs(float(c["variance"] or 0))
    distribution = sorted(by_bu.values(), key=lambda x: -x["count"])

    cards: list[dict[str, Any]] = []
    v = variance.view(tenant_id, s, cut)
    worst = None
    for b in v["by_bu"]:
        a, bud = b["actual"].get("revenue", 0.0), b["budget"].get("revenue", 0.0)
        if bud and a < bud and (worst is None or bud - a > worst[1]):
            worst = (b, bud - a, a, bud)
    if worst:
        b, gap, a, bud = worst
        cards.append({"id": "revenue_below_plan", "tag": "Variance", "severity": "high" if gap / bud > 0.05 else "medium",
                      "headline": f"Revenue below plan in {b['bu_name']}",
                      "finding": f"Year-to-date revenue is {gap / bud * 100:.1f}% below the approved budget.",
                      "why": "Largest shortfall of year-to-date revenue against the approved budget among your units.",
                      "evidence": [{"label": "Actual YTD", "value": a, "unit": "currency"},
                                   {"label": "Budget YTD", "value": bud, "unit": "currency"},
                                   {"label": "Gap", "value": a - bud, "unit": "currency"},
                                   {"label": "Months", "value": _ytd_months(cut), "unit": "text"}],
                      "actions": ["The unit's budget owner explains the gap", "The controller reviews the explanation"],
                      "link": f"/dashboards/actuals-variance?period={cut}", "bu_id": b["bu_id"]})
    if outstanding:
        cards.append({"id": "submissions_late", "tag": "Budget", "severity": "medium",
                      "headline": f"{len(outstanding)} FY{fy} budget submission{'s' if len(outstanding) != 1 else ''} not in",
                      "finding": ", ".join(f"{names.get(x['bu_id'], x['bu_id'])} ({x['state'].replace('_', ' ')}, due "
                                           f"{_day(x['due'])})" for x in outstanding[:4]) + ".",
                      "why": "Submissions not submitted or accepted, with their due date.",
                      "evidence": [{"label": names.get(x["bu_id"], x["bu_id"]), "value": x["state"].replace("_", " "),
                                    "unit": "text"} for x in outstanding[:4]],
                      "actions": ["FP&A chases the owner",
                                  "The FP&A Head accepts an exception at Gate 2 — Submissions complete"],
                      "link": "/dashboards/planning?tab=budget"})
    for r in (forecast.official_runs(tenant_id) if forecast.may_read(s) else [])[:1]:
        rolling = (r.get("metrics") or {}).get("rolling") or {}
        base = (r.get("metrics") or {}).get("baseline_wape") or rolling.get("baseline_wape")
        if rolling.get("wape") is not None and base is not None and rolling["wape"] < base:
            cards.append({"id": "model_beats_baseline", "tag": "Forecast", "severity": "info",
                          "headline": f"{r['spec_name']}: the model beats the seasonal-naive baseline",
                          "finding": f"Rolling WAPE {rolling['wape'] * 100:.1f}% against {base * 100:.1f}% for the "
                                     "baseline, on the same backtest origins.",
                          "why": "An official run whose rolling backtest error is below the baseline's.",
                          "evidence": [{"label": "Model WAPE", "value": rolling["wape"], "unit": "ratio"},
                                       {"label": "Baseline WAPE", "value": base, "unit": "ratio"}],
                          "actions": ["The model owner keeps it under monitoring", "The FP&A Head releases the outlook (forecast cycle, Gate 4 — Release the outlook)"],
                          "link": "/dashboards/planning?tab=forecast"})
    for x in store.q("SELECT s.id, s.name, r.summary FROM fpa_scenario s JOIN LATERAL (SELECT summary FROM fpa_scenario_run "
                     "WHERE tenant_id=s.tenant_id AND scenario_id=s.id AND kind='preview' ORDER BY created_at DESC LIMIT 1) r "
                     "ON true WHERE s.tenant_id=%s AND s.status <> 'withdrawn'", (tenant_id,)):
        cons = (x["summary"] or {}).get("constraints") or {}
        cf = cons.get("cash_floor") or {}
        if cf.get("status") == "BREACH":
            cards.append({"id": f"scenario_breach_{x['id']}", "tag": "Scenario", "severity": "high",
                          "headline": f"Scenario “{x['name']}” breaches the minimum cash",
                          "finding": f"Closing cash falls below the minimum from "
                                     f"{_month(cf['worst_period']) if cf.get('worst_period') else 'a forward month'}.",
                          "why": "A saved scenario's preview breaches the cash-floor constraint (simulated, not a forecast).",
                          "evidence": [{"label": "Lowest cash", "value": cf.get("value"), "unit": "currency"},
                                       {"label": "Minimum cash", "value": cf.get("limit"), "unit": "currency"}],
                          "actions": ["Treasury reviews funding options", "The FP&A Head decides in the forecast cycle"],
                          "link": "/dashboards/planning?tab=scenarios"})
            break
    focus = None
    if distribution:
        f = distribution[0]
        b = next((x for x in v["by_bu"] if x["bu_id"] == f["bu_id"]), None)
        sub = next((x for x in subs if x["bu_id"] == f["bu_id"]), None)
        bullets = [f"{f['count']} material variance{'s' if f['count'] != 1 else ''} open at the {_month(cut)} close"]
        if b:
            for ln in ("revenue", "personnel", "other_opex"):
                a, bud = b["actual"].get(ln), b["budget"].get(ln)
                if a is not None and bud:
                    bullets.append(f"{ln.replace('_', ' ').capitalize()} YTD {_money(a - bud, co.get('reporting_currency'), sign=True)} "
                                   "against budget")
        if sub:
            bullets.append(f"FY{fy} submission: {sub['state'].replace('_', ' ')}")
        focus = {"bu_id": f["bu_id"], "bu_name": f["bu_name"], "bullets": bullets,
                 "why": "The unit with the most open material variances at the latest close.",
                 "recommendation": "The budget owner explains the open variances; the controller reviews them before "
                                   "the monthly pack.",
                 "decider": "Budget owner, then financial controller",
                 "ask": f"Why is {f['bu_name']} behind budget this year, and what should we do about it?"}
    head = overview.head_queue(tenant_id, s)["counts"] if "fpa:gate:approve:any" in s.perms else None
    return {"cutoff": cut, "money": money, "prioritization": prioritization, "variances_by_bu": distribution,
            "insight_cards": cards, "focus": focus, "head_queue": head}
