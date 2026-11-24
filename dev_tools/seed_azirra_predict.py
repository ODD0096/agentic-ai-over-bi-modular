"""Seed the Predictive Intelligence demo for the synthetic Azirra tenant, through the API, as its people would:

  reset (synthetic tenant only) → discovery → three specifications (water production, oil production, revenue) →
  experiments → water: the lag-feature model beats every baseline but its interval coverage is measured on too few
  months, so an administrator overrides that one criterion with a reason; then submit, independent validation (Maya
  Fares), business sign-off (Leena Haddad), approval and production authorisation (Hala Nasser), official forecast,
  two published widgets, monitoring → oil: no model beats the naive baseline, so nothing is submitted (an honest
  result) → revenue: submitted, blocked by its acceptance criteria, with an exploratory run.

Run inside the backend container:  docker compose exec -T auto-ontology python - < dev_tools/seed_azirra_predict.py
Discovery uses the model, so candidate wording can differ between runs; the targets are picked by their measure.
"""

import time

import httpx
import psycopg

from auto_ontology.server import tenancy

B = "http://localhost:3001/api"
EMAIL = {"admin": "azirra.demo.admin@demo.example", "owner": "leena.haddad@demo.example",
         "validator": "maya.fares@demo.example", "approver": "hala.nasser@demo.example"}
with psycopg.connect(tenancy._dsn("auto_ontology")) as c:
    ids = {e: i for i, e in c.execute('SELECT id, email FROM frontend."user"').fetchall()}
U = {k: ids[v] for k, v in EMAIL.items()}
from auto_ontology.server.identity import signed_headers  # noqa: E402

H = lambda k: signed_headers(U[k])  # noqa: E731 — signed per call


def ok(r: httpx.Response, label: str) -> dict:
    if r.status_code >= 400:
        raise SystemExit(f"{label}: {r.status_code} {r.text[:300]}")
    print(f"{label}: ok")
    return r.json()


ok(httpx.post(f"{B}/predict/demo/reset", headers=H("admin"), timeout=60), "reset")
for role, who in (("validator", "validator"), ("approver", "approver")):
    ok(httpx.put(f"{B}/predict/roles", headers=H("admin"), json={"user_id": U[who], "role": role}, timeout=30), f"role {role}")
try:  # discovery asks the model; without one the four targets below are defined by hand instead
    _r = httpx.post(f"{B}/predict/discover", headers=H("admin"), timeout=900)
    cands = ok(_r, "discovery") if _r.status_code < 400 else []
    if _r.status_code >= 400:
        print(f"discovery: skipped ({_r.status_code}, no model reachable?) - targets are defined by hand")
except httpx.HTTPError as exc:
    cands = []
    print(f"discovery: skipped ({type(exc).__name__}) - targets are defined by hand")


def pick(measure: str, table_part: str, manual: dict) -> dict:
    """The discovered candidate for this measure, or the same target defined by hand when discovery worded it otherwise."""
    found = next((c for c in cands if c["kind"] == "forecast" and c["target"].get("measure_column") == measure
                  and table_part in c["target"]["table"] and c["feasibility_status"] not in ("insufficient", "rejected")), None)
    return found or ok(httpx.post(f"{B}/predict/candidates", headers=H("admin"), json=manual, timeout=120), f"target defined by hand: {manual['name']}")


specs = {}
for key, cand, name, purpose, defn in (
    ("power", pick("consumed_mwh", "site_power_daily", {"name": "Monthly site power consumption", "business_definition": "Average electricity consumed per day in each month, all facilities, MWh/day.",
                   "table": "utilities.site_power_daily", "date_column": "power_date", "measure_column": "consumed_mwh", "aggregation": "sum", "semantics": "flow",
                   "per_day": True, "unit": "MWh/day"}), "Site power forecast", "Electricity contracts and cooling-season capacity planning for the next six months.",
     "Average electricity consumed per day in each month, all facilities, MWh/day."),
    ("water", pick("water_bbl", "production_daily", {"name": "Monthly produced water", "business_definition": "Average produced water per day in each month, bbl/d.",
                   "table": "well_ops.production_daily", "date_column": "prod_date", "measure_column": "water_bbl", "aggregation": "sum", "semantics": "flow",
                   "per_day": True, "unit": "bbl/day"}), "Produced water forecast", "Water handling and disposal capacity planning for the next six months.",
     "Average produced water per day in each month, all wells, bbl/d."),
    ("oil", pick("oil_bbl", "production_daily", {"name": "Monthly oil production", "business_definition": "Average oil and condensate production per day in each month, bbl/d.",
                 "table": "well_ops.production_daily", "date_column": "prod_date", "measure_column": "oil_bbl", "aggregation": "sum", "semantics": "flow",
                 "per_day": True, "unit": "bbl/day"}), "Oil production forecast", "Production planning and cargo nominations for the next six months.",
     "Average oil and condensate production per day in each month, all wells, bbl/d."),
    ("revenue", pick("amount_usd", "commercial_invoice", {"name": "Monthly invoiced revenue", "business_definition": "Invoiced revenue per month in USD.",
                     "table": "erp_finance.commercial_invoice", "date_column": "revenue_month", "measure_column": "amount_usd", "aggregation": "sum",
                     "semantics": "flow", "per_day": False, "unit": "USD"}), "Revenue forecast", "Monthly revenue outlook for the cash plan; decision support, not the budget.",
     "Invoiced revenue per month in USD (crude cargoes and sales gas), all divisions."),
):
    s = ok(httpx.post(f"{B}/predict/specs", headers=H("admin"), json={"candidate_id": cand["id"], "name": name, "purpose": purpose,
           "business_definition": defn, "business_owner_user_id": U["owner"], "horizon_months": 6, "approval_tier": 2,
           "business_unit": {"power": "Facilities & Utilities", "water": "Field Operations", "oil": "Field Operations", "revenue": "Commercial"}[key],
           "override_reason": "Built anyway to compare models with the simple rule the planners use today."
           if cand["feasibility_status"] in ("below_criteria", "below_screening_rule") else None}, timeout=60), f"spec {key}")
    ok(httpx.post(f"{B}/predict/specs/{s['id']}/approve", headers=H("admin"), json={"reason": "Definition, horizon and owner agreed with the business."}, timeout=60), f"spec {key} approved")
    specs[key] = s["id"]


def experiment(sid: int) -> list[dict]:
    e = ok(httpx.post(f"{B}/predict/specs/{sid}/experiments", headers=H("admin"), timeout=60), f"experiment spec {sid}")
    for _ in range(240):
        x = next(a for a in httpx.get(f"{B}/predict/experiments?spec_id={sid}", headers=H("admin"), timeout=60).json() if a["id"] == e["id"])
        if x["status"] in ("done", "failed"):
            break
        time.sleep(3)
    if x["status"] != "done":
        raise SystemExit(f"experiment failed: {x.get('error')}")
    return httpx.get(f"{B}/predict/experiments/{e['id']}/models", headers=H("admin"), timeout=60).json()


checklist = [{"item": k, "result": "pass", "note": "Reviewed in the model passport."} for k in
             ("Business purpose", "Data", "Methodology", "Backtesting", "Benchmarking", "Explainability", "Robustness", "Limitations", "Monitoring", "Governance")]


def to_production(key: str, use: str, widgets: list[tuple[str, str, list[str], int]]) -> None:
    """The best version that meets the acceptance criteria goes through validation, sign-off, approval and production."""
    models = experiment(specs[key])
    passing = [m for m in models if not m["is_baseline"] and (m.get("acceptance") or {}).get("all_pass")]
    if not passing:
        cands = [m for m in models if not m["is_baseline"]]
        best = min(cands, key=lambda m: (m.get("metrics") or {}).get("rolling", {}).get("wape") or 9)
        failing = [c for c in (best.get("acceptance") or {}).get("criteria", []) if not c["pass"]]
        if any("covers" not in c["criterion"] for c in failing):
            raise SystemExit(f"{key}: no version meets the criteria: {[c['criterion'] for c in failing]}")
        for c in failing:  # only an interval measured on too few months is overridden, with the reason on record
            ok(httpx.post(f"{B}/predict/models/{best['id']}/override", headers=H("admin"), json={"criterion": c["criterion"],
               "reason": "Coverage is measured on too few backtest months for a calibrated interval; accepted for planning, re-check after six live months."}, timeout=60),
               f"{key} coverage criterion overridden (admin)")
    else:
        best = min(passing, key=lambda m: (m.get("metrics") or {}).get("rolling", {}).get("wape") or 9)
    mid = best["id"]
    ok(httpx.post(f"{B}/predict/models/{mid}/submit", headers=H("admin"), timeout=60), f"{key} submitted")
    ok(httpx.post(f"{B}/predict/models/{mid}/validate", headers=H("validator"), json={"checklist": checklist, "conclusion": "pass",
       "reason": "Beats the naive and seasonal baselines on the rolling origins and on the holdout; behaviour stable under stress."}, timeout=60), f"{key} validated (Maya Fares)")
    ok(httpx.post(f"{B}/predict/models/{mid}/signoff", headers=H("owner"), json={"decision": "approve", "reason": f"Fit for {use}."}, timeout=60),
       f"{key} signed off (Leena Haddad)")
    ok(httpx.post(f"{B}/predict/models/{mid}/approve", headers=H("approver"), json={"decision": "approve",
       "reason": "Independent validation passed; tier 2 decision support."}, timeout=60), f"{key} approved (Hala Nasser)")
    ok(httpx.post(f"{B}/predict/models/{mid}/deploy", headers=H("approver"), json={"reason": f"Authorised for {use}."}, timeout=60), f"{key} in production")
    ok(httpx.post(f"{B}/predict/specs/{specs[key]}/forecast", headers=H("admin"), json={}, timeout=180), f"official {key} forecast")
    for kind, title, places, horizon in widgets:
        ok(httpx.post(f"{B}/predict/insights/widgets", headers=H("admin"), json={"spec_id": specs[key], "kind": kind, "title": title,
           "horizon": horizon, "placements": places, "audience": "everyone",
           "reason": "Planners asked for the approved outlook where they work."}, timeout=60), f"widget published: {title}")


to_production("water", "water handling and disposal capacity planning",
              [("kpi", "Produced water, next month", ["forecasts"], 1), ("line", "Produced water outlook", ["forecasts"], 6)])
to_production("power", "electricity contracts and cooling-season capacity planning",
              [("next", "Site power, next three months", ["forecasts"], 3)])
ok(httpx.post(f"{B}/predict/monitoring/run", headers=H("admin"), timeout=120), "monitoring")
oil_models = experiment(specs["oil"])
print("oil: best rolling WAPE", min(((m.get("metrics") or {}).get("rolling", {}).get("wape") or 9) for m in oil_models if not m["is_baseline"]),
      "- no candidate passes, nothing submitted" if not any((m.get("acceptance") or {}).get("all_pass") for m in oil_models if not m["is_baseline"]) else "")
rev_models = experiment(specs["revenue"])
cand = next(m for m in rev_models if not m["is_baseline"])
ok(httpx.post(f"{B}/predict/models/{cand['id']}/submit", headers=H("admin"), timeout=60), "revenue submitted (awaiting validation)")
ok(httpx.post(f"{B}/predict/specs/{specs['revenue']}/forecast", headers=H("admin"), json={"model_version_id": cand["id"]}, timeout=120), "exploratory revenue forecast")
print("done")
