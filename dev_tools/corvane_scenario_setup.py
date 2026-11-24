"""Corvane Energy Group (fictional): the Group EBITDA driver model for Scenario Planning, in Predictive Studio.

The owner (20 Nov 2026): Scenario Planning runs on the same governed model as the forecasts, by inference on the same
drivers it was trained on. The approved Group EBITDA forecast (ARIMA) has no drivers, so a what-if cannot move it. This
script, as the platform administrator, defines "Group EBITDA with drivers": the same target (the candidate of the
twelve-month Group EBITDA specification) with the six drivers of the FP&A contract (fpa_store.forecast_driver), and
trains it. The specification stays a draft and every version a candidate: a person approves the specification, approves
and deploys a version and makes the official run in Admin -> Predictive. Until then Scenario Planning says it runs on
the unapproved demo model.

It never calls an approve, sign-off, deploy, override or forecast route.

    docker exec -i -e CVN_REASON="<your reason>" auto-ontology python - < dev_tools/corvane_scenario_setup.py
CVN_REASON is the reason a person gives to build it although the pre-test found no model meeting the criteria; the
API asks for it then. Idempotent: a specification of this name is not defined again; it is trained again.
"""

import os
import time

import httpx
import psycopg

from auto_ontology.server import tenancy
from auto_ontology.server.identity import signed_headers

B = "http://localhost:3001/api"
ADMIN, OWNER = "platform.admin@corvane.example", "cfo@corvane.example"
NAME = "Group EBITDA with drivers"
REASON = os.environ.get("CVN_REASON", "").strip()
BASE = "Group EBITDA"  # the twelve-month specification whose target this one shares
WHAT = (
    "Group EBITDA per month, USD m, forecast from its own history and six drivers (Brent, the 3-2-1 crack, the gas "
    "price, cost inflation, upstream production and USD/EUR), so a scenario can move the drivers."
)

with psycopg.connect(tenancy._dsn("auto_ontology")) as c:
    ids = {
        e: i for i, e in c.execute('SELECT id, email FROM frontend."user"').fetchall()
    }
with psycopg.connect(tenancy._dsn("corvane_energy_group")) as c:
    drivers = [
        {
            "label": label,
            "table": table,
            "date_column": date_col,
            "measure_column": col,
            "aggregation": "avg",
            "semantics": "stock",
        }
        for label, table, date_col, col in c.execute(
            "SELECT driver_label, driver_table, date_column, value_column FROM fpa_store.forecast_driver "
            "WHERE prediction = %s ORDER BY driver_label",
            (BASE,),
        ).fetchall()
    ]
H = lambda: signed_headers(ids[ADMIN])  # noqa: E731 — signed per call


def ok(r: httpx.Response, label: str) -> dict | list:
    if r.status_code >= 400:
        raise SystemExit(f"{label}: {r.status_code} {r.text[:300]}")
    return r.json()


def get(path: str) -> dict | list:
    for _ in range(20):  # the API restarting under the run: ask again in a moment
        r = httpx.get(f"{B}{path}", headers=H(), timeout=60)
        if r.status_code < 400:
            return r.json()
        time.sleep(10)
    return ok(r, path)


specs = get("/predict/specs")
mine = [s for s in specs if s["name"] == NAME]
if mine:
    spec = max(mine, key=lambda s: s["id"])
    print(f"{NAME}: already defined (specification {spec['id']}, {spec['status']})")
else:
    base = max(
        (
            s
            for s in specs
            if s["name"] == BASE
            and int((s.get("config") or {}).get("horizon_months") or 0) == 12
        ),
        key=lambda s: s["id"],
    )
    spec = ok(
        httpx.post(
            f"{B}/predict/specs",
            headers=H(),
            timeout=120,
            json={
                "candidate_id": base["candidate_id"],
                "name": NAME,
                "business_definition": WHAT,
                "horizon_months": 12,
                "purpose": "Scenario Planning: the twelve-month Group EBITDA with the drivers a scenario moves",
                "business_owner_user_id": ids[OWNER],
                "business_unit": "Company-wide",
                "approval_tier": 2,
                "engines": ["naive", "seasonal_naive"],
                "drivers": drivers,
                # the shared candidate's pre-test may have found no model that met the criteria: building it anyway needs a
                # person's reason, given on the command line, never written here
                **({"override_reason": REASON} if REASON else {}),
            },
        ),
        "specification",
    )
    print(
        f"{NAME}: defined (specification {spec['id']}, drivers {', '.join(d['label'] for d in drivers)}), "
        "awaiting approval"
    )

e = ok(
    httpx.post(f"{B}/predict/specs/{spec['id']}/experiments", headers=H(), timeout=60),
    "train",
)
for _ in range(400):
    x = next(
        a
        for a in get(f"/predict/experiments?spec_id={spec['id']}")
        if a["id"] == e["id"]
    )
    if x["status"] in ("done", "failed"):
        break
    time.sleep(3)
if x["status"] != "done":
    raise SystemExit(f"{NAME}: training {x['status']} {x.get('error') or ''}")
for m in get(f"/predict/experiments/{e['id']}/models"):
    w = ((m.get("metrics") or {}).get("rolling") or {}).get("wape")
    print(
        f"  version {m['id']} {m['version_label']} {m['engine']}: "
        + (
            f"{(1 - w) * 100:.1f}% back-test accuracy"
            if w is not None
            else "no back-test"
        )
    )
print(
    "done: approve the specification, then approve and deploy the gbm_drivers version in Admin -> Predictive"
)
