"""Add the driver-based site power prediction to the synthetic Azirra demo, through the API, without resetting anything:
administrator approval mode, a site power forecast whose model uses outside temperature (weather service) and plant
output (SAP PP) as drivers, approved by the administrator, live, with a chart widget on the Forecasts page. Also
re-makes the official forecasts of the predictions already live (after the demo data was regenerated).

Run inside the backend container:  docker compose exec -T auto-ontology python - < dev_tools/seed_azirra_drivers.py
"""

import time

import httpx
import psycopg

from auto_ontology.server import tenancy

B = "http://localhost:3001/api"
with psycopg.connect(tenancy._dsn("auto_ontology")) as c:
    ids = {e: i for i, e in c.execute('SELECT id, email FROM frontend."user"').fetchall()}
ADMIN, OWNER = ids["azirra.demo.admin@demo.example"], ids["leena.haddad@demo.example"]
from auto_ontology.server.identity import signed_headers  # noqa: E402

def H() -> dict:  # noqa: N802 — signed per request (a signature is valid for about 60 s)
    return signed_headers(ADMIN)


def ok(r: httpx.Response, label: str) -> dict:
    if r.status_code >= 400:
        raise SystemExit(f"{label}: {r.status_code} {r.text[:300]}")
    print(f"{label}: ok")
    return r.json()


ok(httpx.put(f"{B}/predict/settings/approval-mode", headers=H(), json={"mode": "admin", "reason": "The demo organisation approves models by its administrator."}, timeout=30), "approval mode: administrator")
for s in httpx.get(f"{B}/predict/specs", headers=H(), timeout=60).json():
    if s.get("deployed_version"):
        r = httpx.post(f"{B}/predict/specs/{s['id']}/forecast", headers=H(), json={}, timeout=180)
        print(f"official forecast {s['name']}: {r.status_code}")
specs = {s["name"]: s for s in httpx.get(f"{B}/predict/specs", headers=H(), timeout=60).json()}
NAME = "Site power forecast with drivers"
if NAME in specs:
    raise SystemExit(f"{NAME} exists already; nothing to add.")
cand = ok(httpx.post(f"{B}/predict/candidates", headers=H(), json={
    "name": "Monthly site power with its drivers", "business_definition": "Average electricity consumed per day in each month, all facilities, MWh/day.",
    "table": "utilities.site_power_daily", "date_column": "power_date", "measure_column": "consumed_mwh", "aggregation": "sum",
    "semantics": "flow", "per_day": True, "unit": "MWh/day", "horizon_months": 6}, timeout=300), "candidate")
drivers = [
    {"label": "Outside temperature", "table": "weather_service.site_weather_daily", "date_column": "weather_date", "measure_column": "mean_temp_c",
     "aggregation": "avg", "per_day": False, "semantics": "flow"},
    {"label": "Plant output", "table": "sap_pp.plant_output_daily", "date_column": "output_date", "measure_column": "processed_kboe",
     "aggregation": "sum", "per_day": True, "semantics": "flow"},
]
spec = ok(httpx.post(f"{B}/predict/specs", headers=H(), json={
    "candidate_id": cand["id"], "name": NAME, "purpose": "Electricity contracts and cooling-season capacity, explained by temperature and plant output.",
    "business_definition": "Average electricity consumed per day in each month, all facilities, MWh/day.", "business_owner_user_id": OWNER,
    "business_unit": "Facilities & Utilities", "horizon_months": 6, "approval_tier": 2, "drivers": drivers,
    "override_reason": "Built with drivers to explain consumption." if cand["feasibility_status"] in ("below_criteria", "below_screening_rule") else None},
    timeout=120), "specification with drivers")
ok(httpx.post(f"{B}/predict/specs/{spec['id']}/approve", headers=H(), json={"reason": "Target, drivers, horizon and owner agreed."}, timeout=60), "specification approved")
e = ok(httpx.post(f"{B}/predict/specs/{spec['id']}/experiments", headers=H(), timeout=60), "experiment started")
for _ in range(300):
    x = next(a for a in httpx.get(f"{B}/predict/experiments?spec_id={spec['id']}", headers=H(), timeout=60).json() if a["id"] == e["id"])
    if x["status"] in ("done", "failed"):
        break
    time.sleep(3)
if x["status"] != "done":
    raise SystemExit(f"experiment failed: {x.get('error')}")
models = httpx.get(f"{B}/predict/experiments/{e['id']}/models", headers=H(), timeout=60).json()
m = next((m for m in models if m["engine"] == "gbm_drivers"), None)
if not m:
    raise SystemExit("no driver model in the experiment")
print("driver model:", m["version_label"], "rolling WAPE", round(m["metrics"]["rolling"]["wape"], 4))
for c in [c for c in (m.get("acceptance") or {}).get("criteria", []) if not c["pass"]]:
    if "covers" not in c["criterion"]:
        raise SystemExit(f"the driver model misses: {c['criterion']}")
    ok(httpx.post(f"{B}/predict/models/{m['id']}/override", headers=H(), json={"criterion": c["criterion"],
       "reason": "Coverage measured on too few backtest months; accepted for planning, re-check after six live months."}, timeout=60), "coverage overridden")
ok(httpx.post(f"{B}/predict/models/{m['id']}/admin-approve", headers=H(), json={"decision": "approve",
   "reason": "Beats the simple rules; temperature explains the summer peak."}, timeout=60), "approved by the administrator")
ok(httpx.post(f"{B}/predict/models/{m['id']}/deploy", headers=H(), json={"reason": "Live for the cooling-season capacity plan."}, timeout=60), "in production")
ok(httpx.post(f"{B}/predict/specs/{spec['id']}/forecast", headers=H(), json={}, timeout=180), "official forecast")
ok(httpx.post(f"{B}/predict/insights/widgets", headers=H(), json={"spec_id": spec["id"], "kind": "line", "title": "Site power with its drivers",
   "horizon": 6, "placements": ["forecasts"], "audience": "everyone", "reason": "Planners asked for the outlook with its drivers."}, timeout=60), "widget published")
print("done")
