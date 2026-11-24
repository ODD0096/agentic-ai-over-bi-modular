"""Corvane Energy Group (fictional): prepare its forecasts in Predictive Studio, through the API, and stop before approval.

The owner (20 Nov 2026): "prepare the new forecasts in Predictive Studio; I approve them myself". So this script, as
the platform administrator, (1) defines the five new predictions (a hand-defined target, then a specification, never
approved here), and (2) trains every Corvane prediction again on the warehouse's history (the five new ones and the
eight that are in use). Every trained version ends as a candidate; the deployed versions and their official forecasts
are not touched. A person approves the specifications, approves and deploys a version and makes the official run in
Admin -> Predictive; until then the dashboards show what was approved before.

It never calls: /specs/{id}/approve, /models/{id}/submit|validate|signoff|approve|admin-approve|deploy|override,
/specs/{id}/rollback, /specs/{id}/forecast, /predict/demo/reset.

Run inside the backend container, after the warehouse and the catalog ingest:
    docker exec -i auto-ontology python - < dev_tools/corvane_predict_setup.py
Idempotent: a prediction that already has a specification is not defined again.
"""

import time

import httpx
import psycopg

from auto_ontology.server import tenancy
from auto_ontology.server.identity import signed_headers

B = "http://localhost:3001/api"
ADMIN, OWNER = "platform.admin@corvane.example", "cfo@corvane.example"
# the reason the owner gave on 19 Nov 2026 for the predictions below the screening rule (kept as it was given)
OVERRIDE = ("The owner asked on 19 Nov 2026 to train on the earlier years, test on the last year and forecast the next "
            "twelve months.")
# name, series table, value column, aggregation, per day, unit, what it is
NEW = [
    ("Group net income", "fpa_series.net_income_monthly", "net_income_usd_m", "sum", False, "USD m",
     "The group's net income per month: EBITDA less depreciation and amortisation, finance costs and income tax."),
    ("Capital expenditure", "fpa_series.capex_group_monthly", "capex_usd_m", "sum", False, "USD m",
     "The group's capital spending per month across its projects (AFEs)."),
    ("Free cash flow", "fpa_series.free_cash_flow_monthly", "fcf_usd_m", "sum", False, "USD m",
     "The group's free cash flow per month: operating cash flow less capital expenditure."),
    ("Refinery throughput", "fpa_series.refinery_throughput_monthly", "throughput_kbbl_d", "avg", True, "kbbl/d",
     "The refinery's average daily throughput in the month."),
    ("Gas plant throughput", "fpa_series.midstream_throughput_monthly", "throughput_mmscf_d", "avg", True, "MMscfd",
     "The gas plant's average daily throughput in the month."),
]
# the predictions in use (their specifications were set up in the app on 18-19 Nov 2026)
IN_USE = ["Group EBITDA", "Upstream EBITDA", "Refining & Marketing EBITDA", "Midstream & Corporate EBITDA",
          "Group revenue", "Upstream production", "Operating costs", "Operating cash flow"]

with psycopg.connect(tenancy._dsn("auto_ontology")) as c:
    ids = {e: i for i, e in c.execute('SELECT id, email FROM frontend."user"').fetchall()}
H = lambda: signed_headers(ids[ADMIN])  # noqa: E731 — signed per call


def ok(r: httpx.Response, label: str) -> dict | list:
    if r.status_code >= 400:
        raise SystemExit(f"{label}: {r.status_code} {r.text[:300]}")
    return r.json()


def latest_spec(name: str) -> dict | None:
    """The newest twelve-month specification of this name, if there is one."""
    specs = [s for s in ok(httpx.get(f"{B}/predict/specs", headers=H(), timeout=60), "specifications")
             if s["name"] == name and int((s.get("config") or {}).get("horizon_months") or s.get("horizon_months") or 12) == 12]
    return max(specs, key=lambda s: s["id"]) if specs else None


# 1. the five new predictions: a hand-defined target, then a specification (a draft; a person approves it)
for name, table, column, agg, per_day, unit, what in NEW:
    if latest_spec(name):
        print(f"{name}: already defined")
        continue
    cand = ok(httpx.post(f"{B}/predict/candidates", headers=H(), timeout=180, json={
        "name": name, "business_definition": what, "table": table, "date_column": "period_month",
        "measure_column": column, "aggregation": agg, "semantics": "flow", "per_day": per_day, "unit": unit,
        "horizon_months": 12}), f"{name}: target")
    body = {"candidate_id": cand["id"], "name": name, "business_definition": what, "horizon_months": 12,
            "purpose": f"Forecast of {name} for the next twelve months, for the AI Cockpit and the dashboards",
            "business_owner_user_id": ids[OWNER], "business_unit": "Company-wide", "approval_tier": 2, "engines": []}
    if cand.get("feasibility_status") in ("below_criteria", "below_screening_rule"):
        body["override_reason"] = OVERRIDE
    spec = ok(httpx.post(f"{B}/predict/specs", headers=H(), json=body, timeout=120), f"{name}: specification")
    print(f"{name}: defined (specification {spec['id']}, {cand.get('feasibility_status')}), awaiting approval")

# 2. train every prediction again, a few at a time (each run is a thread in the API; the AutoML worker is shared)
todo = [(n, latest_spec(n)) for n in [x[0] for x in NEW] + IN_USE]
for k in range(0, len(todo), 3):
    running = []
    for name, spec in todo[k:k + 3]:
        if not spec:
            print(f"{name}: no specification, not trained")
            continue
        e = ok(httpx.post(f"{B}/predict/specs/{spec['id']}/experiments", headers=H(), timeout=60), f"{name}: train")
        running.append((name, spec["id"], e["id"]))
    for name, sid, eid in running:
        for _ in range(400):
            r = httpx.get(f"{B}/predict/experiments?spec_id={sid}", headers=H(), timeout=60)
            if r.status_code >= 400:  # the API restarting under the run: ask again in a moment
                time.sleep(10)
                continue
            x = next(a for a in r.json() if a["id"] == eid)
            if x["status"] in ("done", "failed"):
                break
            time.sleep(3)
        if x["status"] != "done":
            print(f"{name}: training {x['status']} {x.get('error') or ''}")
            continue
        models = ok(httpx.get(f"{B}/predict/experiments/{eid}/models", headers=H(), timeout=60), "models")
        # the rolling back-test's weighted error (a share) per version; accuracy = 1 - that error
        scored = [m for m in models if ((m.get("metrics") or {}).get("rolling") or {}).get("wape") is not None]
        best = min(scored, key=lambda m: m["metrics"]["rolling"]["wape"], default=None)
        print(f"{name}: trained, {len(models)} candidate versions"
              + (f", best {best['engine']} at {(1 - best['metrics']['rolling']['wape']) * 100:.1f}% accuracy"
                 if best else ""))
print("done: every version is a candidate; approve and deploy in Admin -> Predictive")
