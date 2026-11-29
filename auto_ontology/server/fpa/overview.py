"""The Dashboard Overview and the FP&A parts of Home (spec v2.0 C3, C4, D1).

Overview tiles follow one contract (C3): ``dashboard_id, title, question, owner_module, audience, has_access, enabled,
preview_metrics (≤ 3), preview_asof, status, primary_deep_link, data_quality_label``. Preview values come from the
same services and the same scope as the dashboard itself — never a second, hand-kept count — and a dashboard whose
data is not there says ``Needs data`` / ``Not reviewed`` instead of showing a zero.

Which dashboards a person sees: switched on for the organisation (module + capability), in the Admin display order,
and allowed for one of the person's business roles; nobody gets a dashboard as a fallback.
"""

from __future__ import annotations

import calendar
from typing import Any

from auto_ontology.server.work import permissions

from . import control, data, model, peers, plans, scope as sc, settings, store, variance

ROUTES = {"planning": "/dashboards/planning", "budget_control": "/dashboards/budget-control",
          "actuals_variance": "/dashboards/actuals-variance", "peer_benchmarking": "/dashboards/peer-benchmarking"}
CAPABILITY = {"planning": "planning", "budget_control": "budget_control", "actuals_variance": "actuals_variance",
              "peer_benchmarking": "peer_benchmarking"}
#: business roles that see each dashboard (spec H1)
AUDIENCE = {
    "planning": {"head_fpa", "cfo", "fpa_analyst", "fpa_reviewer", "financial_controller", "budget_owner", "treasury",
                 "hr_partner", "auditor", "fpa_publisher", "data_steward", "project_owner", "investment_committee",
                 "strategy_analyst"},
    "budget_control": {"head_fpa", "cfo", "fpa_analyst", "financial_controller", "budget_owner", "auditor", "treasury"},
    "actuals_variance": {"head_fpa", "cfo", "fpa_analyst", "fpa_reviewer", "financial_controller", "budget_owner",
                         "auditor", "data_steward"},
    "peer_benchmarking": {"head_fpa", "cfo", "fpa_analyst", "strategy_analyst", "auditor"},
}


def _meta() -> dict[str, Any]:
    from modules._platform import registry  # noqa: PLC0415

    return registry.get("budgeting_fpa").manifest.get("dashboard_meta") or {}


def allowed(tenant_id: str, s: sc.Scope) -> list[str]:
    """The person's dashboards in the organisation's order (the tiles, the tab strip and the arrows all use this)."""
    cfg = settings.model(tenant_id)
    caps = set(cfg.general.enabled_capabilities)
    order = list(cfg.general.dashboard_order)
    if not cfg.peer_benchmarking.enabled:
        order = [d for d in order if d != "peer_benchmarking"]
    return [d for d in order if CAPABILITY[d] in caps and AUDIENCE[d] & s.roles and not s.empty]


def _fmt(v: Any) -> Any:
    return None if v is None else round(float(v), 2) if isinstance(v, (int, float)) else v


def _mon(period: str) -> str:
    """ "2026-11" → "Nov 2026". """
    return f"{calendar.month_abbr[int(period[5:7])]} {period[:4]}"


def _planning(tenant_id: str, s: sc.Scope) -> dict[str, Any]:
    pid = model.working_plan_id(tenant_id)
    if not pid:
        return {"status": "Needs data", "metrics": [], "asof": data.cutoff(tenant_id)}
    plan = store.q("SELECT name, status FROM fpa_plan WHERE tenant_id=%s AND id=%s", (tenant_id, pid), one=True)
    if not s.all:  # TS-P0-01: the plan's KPIs are group figures; a narrower scope gets its own submissions only
        bv = plans.budget_view(tenant_id, s)
        subs = next((t["value"] for t in bv.get("tiles", []) if t["id"] == "open_submissions"), None)
        return {"status": "Draft" if plan["status"] == "draft" else plan["status"].capitalize(),
                "asof": data.cutoff(tenant_id),
                "metrics": [{"label": "Revenue, next 12 months", "value": None, "unit": "currency", "basis": sc.GROUP_ONLY},
                            {"label": "EBITDA, next 12 months", "value": None, "unit": "currency", "basis": sc.GROUP_ONLY},
                            {"label": "Open submissions", "value": subs, "unit": "count",
                             "basis": f"FY{bv.get('fiscal_year')} budget submissions not in, in your scope"}],
                "data_quality": None, "spark": []}
    inp, res = model.run(tenant_id, pid)
    st = model.status(inp, res)
    if st["status"] == "FAILED_CONTROL":  # TS-P1-05: a failed control shows no KPI as a figure
        return {"status": plan["status"].capitalize(), "asof": inp.cutoff, "data_quality": "Engine check failed",
                "metrics": [{"label": lbl, "value": None, "unit": "currency",
                             "basis": "Not shown: an engine check failed (" + ", ".join(map(str, st["failed"])) + ")"}
                            for lbl in ("Revenue, next 12 months", "EBITDA, next 12 months")], "spark": []}
    k = model.kpis(res)
    bv = plans.budget_view(tenant_id, s)
    open_subs = next((t["value"] for t in bv.get("tiles", []) if t["id"] == "open_submissions"), None)
    return {"status": "Draft" if plan["status"] == "draft" else "Approved" if plan["status"] in ("approved", "published")
            else plan["status"].capitalize(), "asof": inp.cutoff,
            "metrics": [{"label": "Revenue, next 12 months", "value": _fmt(k["revenue_fy"]), "unit": "currency",
                         "basis": f"Sum of revenue over {_mon(inp.periods[0])} – {_mon(inp.periods[-1])} (the next 12 months), {plan['name']}"},
                        {"label": "EBITDA, next 12 months", "value": _fmt(k["ebitda_fy"]), "unit": "currency",
                         "basis": f"Sum of EBITDA over {_mon(inp.periods[0])} – {_mon(inp.periods[-1])} (the next 12 months)"},
                        {"label": "Open submissions", "value": open_subs, "unit": "count",
                         "basis": f"FY{bv.get('fiscal_year')} budget submissions not in"}],
            "data_quality": "Engine checks pass" if st["status"] == "VERIFIED" else
            "Incomplete actuals: " + ", ".join(st["missing"][:4]),
            "spark": [_fmt(res.group["closing_cash"][p]) for p in inp.periods]}


def _control(tenant_id: str, s: sc.Scope) -> dict[str, Any]:
    pos = control.position(tenant_id, s)
    if pos["needs"]:
        return {"status": "Needs data", "metrics": [], "asof": pos["cutoff"], "note": pos["needs"]}
    t = {x["id"]: x for x in pos["tiles"]}
    return {"status": "Approved budget", "asof": pos["cutoff"],
            "metrics": [{"label": "Available", "value": _fmt(t["available"]["value"]), "unit": "currency",
                         "basis": t["available"]["basis"]},
                        {"label": "Committed", "value": _fmt(t["open_commitments"]["value"]), "unit": "currency",
                         "basis": t["open_commitments"]["basis"]},
                        {"label": "Exceptions", "value": t["available"].get("badge"), "unit": "count",
                         "basis": "Budget codes overspent or near exhausted"}]}


def _variance(tenant_id: str, s: sc.Scope) -> dict[str, Any]:
    v = variance.view(tenant_id, s)
    if v["needs"]:
        return {"status": "Needs data", "metrics": [], "asof": v["period"], "note": v["needs"]}
    t = {x["id"]: x for x in v["tiles"]}
    return {"status": "Closed actuals", "asof": v["period"],
            "metrics": [{"label": "EBITDA vs budget YTD", "value": _fmt(t["variance"]["value"]), "unit": "currency",
                         "basis": t["variance"]["basis"]},
                        {"label": "Open explanations", "value": t["open_explanations"]["value"], "unit": "count",
                         "basis": t["open_explanations"]["basis"]},
                        {"label": "Balanced entities", "value": t["reconciliation"]["value"], "unit": "text",
                         "basis": t["reconciliation"]["basis"]}],
            "spark": [_fmt(a - b) for a, b in zip(v["series"]["ebitda"]["actual"], v["series"]["ebitda"]["budget"])]}


def _peers(tenant_id: str, s: sc.Scope) -> dict[str, Any]:
    real = [b for b in peers.overview(tenant_id)["baskets"] if not b["synthetic"]]
    if not real:
        return {"status": "Needs data", "metrics": [], "asof": None}
    b = real[0]
    snap = b["snapshot"]
    status = ("Reviewed" if snap and snap["state"] == "current" else "Stale" if snap
              else "Not reviewed")
    return {"status": status, "asof": (snap or {}).get("published_at"),
            "metrics": [{"label": "Peer companies", "value": b["included"], "unit": "count",
                         "basis": f"Included in {b['name']}"},
                        {"label": "Reports reviewed", "value": f"{b['reviewed_companies']} of {len(b['members'])}",
                         "unit": "text", "basis": "Companies whose extracted facts a person confirmed"},
                        {"label": "Benchmark", "value": "Published" if snap else "Not published", "unit": "text",
                         "basis": "A frozen, reviewed snapshot (W07)"}]}


PREVIEW = {"planning": _planning, "budget_control": _control, "actuals_variance": _variance,
           "peer_benchmarking": _peers}


def overview(tenant_id: str, s: sc.Scope) -> dict[str, Any]:
    meta = _meta()
    dash = allowed(tenant_id, s)
    tiles = []
    for d in dash:
        m = meta.get(d) or {}
        try:
            p = PREVIEW[d](tenant_id, s)
        except data.NeedsSetup as exc:
            p = {"status": "Needs data", "metrics": [], "asof": None, "note": str(exc)}
        tiles.append({"dashboard_id": d, "title": m.get("title", d), "question": m.get("question"),
                      "owner_module": "budgeting_fpa", "audience": sorted(AUDIENCE[d]), "has_access": True,
                      "enabled": True, "preview_metrics": p.get("metrics", [])[:3], "preview_asof": p.get("asof"),
                      "status": p.get("status"), "primary_deep_link": ROUTES[d], "tabs": m.get("tabs"),
                      "data_quality_label": p.get("data_quality") or p.get("note"), "spark": p.get("spark")})
    return {"dashboards": dash, "tiles": tiles, "routes": ROUTES,
            "empty": None if dash else "No dashboard is assigned to you yet: ask your administrator."}


def context(tenant_id: str, s: sc.Scope) -> dict[str, Any]:
    """What every FP&A screen's header needs: company, scale, cutoff, versions, the person's roles and scope."""
    t = sc.tenant_of(tenant_id)
    try:
        co = data.company(tenant_id)
        h = data.hierarchy(tenant_id)
        cut = data.cutoff(tenant_id)
        needs = None
    except data.NeedsSetup as exc:
        co, h, cut, needs = {}, {"entities": {}, "bus": {}, "cost_centers": {}}, None, str(exc)
    wp = model.working_plan_id(tenant_id) if not needs else None
    plan = store.q("SELECT id, name, status FROM fpa_plan WHERE tenant_id=%s AND id=%s", (tenant_id, wp), one=True) if wp else None
    return {"organisation": t.display_name, "synthetic": t.synthetic, "banner": t.data_banner,
            "company": co, "currency": co.get("reporting_currency") or t.reporting_currency,
            "scale": co.get("amount_scale"), "cutoff": cut, "needs": needs,
            "entities": [{"id": e, "name": v.get("entity_name"), "segment": v.get("segment")}
                         for e, v in sorted(h["entities"].items()) if s.allows(entity_id=e) or s.all],
            "business_units": [{"id": b, "name": v.get("bu_name"), "entity_id": v.get("entity_id")}
                               for b, v in sorted(h["bus"].items()) if s.allows(bu_id=b, h=h)],
            "forecast_version": plan, "scope": s.public(),
            "roles": [{"id": r, "label": permissions.ROLES[r]["label"]} for r in sorted(s.roles)],
            "dashboards": allowed(tenant_id, s), "settings_version": settings.current(tenant_id)["version"]}


def head_queue(tenant_id: str, s: sc.Scope) -> dict[str, Any]:
    """The FP&A Head's approval queue (spec C4): gates awaiting a decision, post-gate findings, overrides and stale
    reviews in this organisation's FP&A workspaces."""
    pending = store.q("""SELECT w.id, w.title, w.process_id, w.impact, w.due_at, w.created_at FROM work_item w
                          WHERE w.tenant_id=%s AND w.module_id='budgeting_fpa' AND w.type IN ('decision','approval')
                            AND w.state='AWAITING_APPROVAL' ORDER BY w.due_at NULLS LAST, w.created_at""", (tenant_id,))
    reqs = store.q("""SELECT q.*, v.status AS review_status, v.overridable, v.summary, v.id AS review_id,
                             (SELECT count(*) FROM gate_resolution g WHERE g.tenant_id=q.tenant_id AND g.request_id=q.id) AS resolutions,
                             p.title AS process_title
                        FROM gate_review_request q JOIN process_instance p ON p.tenant_id=q.tenant_id AND p.id=q.process_id
                        LEFT JOIN gate_review v ON v.tenant_id=q.tenant_id AND v.id=q.result_id
                       WHERE q.tenant_id=%s AND q.status IN ('queued','running','unavailable','done','stale')
                       ORDER BY q.created_at DESC LIMIT 200""", (tenant_id,))
    findings = [r for r in reqs if r["status"] == "done" and r["review_status"] in ("ADVISORY", "BLOCKER")
                and not r["resolutions"] and _still_reviewing(tenant_id, r)]
    unavailable = [r for r in reqs if r["status"] == "unavailable"]
    running = [r for r in reqs if r["status"] in ("queued", "running")]
    stale = [r for r in reqs if r["status"] == "stale"][:10]
    return {"pending_gates": pending, "postgate_findings": findings, "unavailable": unavailable, "running": running,
            "stale": stale,
            "counts": {"pending_gates": len(pending), "postgate_findings": len(findings),
                       "override_advisory": sum(1 for r in findings if r["review_status"] == "ADVISORY"),
                       "needs_rework": sum(1 for r in findings if r["review_status"] == "BLOCKER"),
                       "unavailable": len(unavailable), "running": len(running)}}


def _still_reviewing(tenant_id: str, r: dict[str, Any]) -> bool:
    st = store.q("SELECT status FROM process_step_instance WHERE tenant_id=%s AND id=%s", (tenant_id, r["step_instance_id"]),
                 one=True)
    return bool(st and st["status"] == "reviewing")
