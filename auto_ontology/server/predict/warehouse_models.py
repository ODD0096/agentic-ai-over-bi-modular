"""The governed model facts the dashboards read, written with every official publication.

The FP&A dashboards show, next to each published forecast, the model it came from: its engine and accuracy, the other
candidates it was chosen from, its back-test by origin and — for a driver model — how much each driver moves it. Until
26 Nov 2026 those tables (``predictive.model_candidate``, ``backtest_origin``, ``driver_sensitivity``, ``price_case``)
held a demo forecast run (``fpa/cockpit/forecasting.py``), not the models in production: Group EBITDA read
"gbm_drivers 96.0%" while its published forecast came from auto_arima v2.1 (owner, 26 Nov 2026: "Yes, fix it").

Now the engine writes them from what it governs: per prediction, the version deployed for its latest published
official run (``promoted``), the candidates of the experiment that version came from, each one's rolling back-test
(accuracy = 100 − WAPE, RMSE share, WAPE per origin) — all from ``pi_model_version``. Sensitivities and price cases are
written only for a deployed model that uses business drivers; for a model on its own history there are none, and the
tables say so by having no rows for it.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

import psycopg

from auto_ontology.server import tenancy

from . import approved, store

NOTE = ("Written by the forecast engine with every official publication: the model deployed for each prediction's latest "
        "published run and the candidates of its experiment, with their rolling back-test.")


def _origin_wape(rows: list[dict[str, Any]]) -> dict[str, float]:
    by: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for r in rows:
        if r.get("actual") is not None and r.get("forecast") is not None:
            by[str(r["origin"])[:10]].append((float(r["actual"]), float(r["forecast"])))
    return {o: 100 * sum(abs(a - f) for a, f in v) / sum(abs(a) for a, _ in v)
            for o, v in by.items() if sum(abs(a) for a, _ in v)}


def _rmse_pct(rows: list[dict[str, Any]]) -> float | None:
    pts = [(float(r["actual"]), float(r["forecast"])) for r in rows
           if r.get("actual") is not None and r.get("forecast") is not None]
    if not pts:
        return None
    mean = sum(abs(a) for a, _ in pts) / len(pts)
    return 100 * math.sqrt(sum((a - f) ** 2 for a, f in pts) / len(pts)) / mean if mean else None


def model_facts(tenant_id: str) -> dict[str, list[tuple]]:
    """The rows for the four tables, from the engine's own records (no warehouse write here)."""
    cands: list[tuple] = []
    origins: list[tuple] = []
    # per prediction the run the dashboards show: its highest published run id (a prediction can have several specs)
    latest: dict[str, dict[str, Any]] = {}
    for h in approved.latest(tenant_id):
        if h["prediction"] not in latest or h["forecast_run_id"] > latest[h["prediction"]]["forecast_run_id"]:
            latest[h["prediction"]] = h
    for h in latest.values():
        run = store.q("SELECT model_version_id, published_at, created_at FROM pi_forecast_run WHERE id=%s AND tenant_id=%s",
                      (h["forecast_run_id"], tenant_id), one=True)
        dep = store.q("SELECT * FROM pi_model_version WHERE id=%s AND tenant_id=%s",
                      ((run or {}).get("model_version_id"), tenant_id), one=True) if run else None
        if not dep:
            continue
        at = run.get("published_at") or run.get("created_at")
        versions = store.q("SELECT * FROM pi_model_version WHERE tenant_id=%s AND experiment_id=%s AND NOT is_baseline "
                           "ORDER BY id", (tenant_id, dep["experiment_id"]))
        seen: set[str] = set()
        for v in versions:
            if v["engine"] in seen and v["id"] != dep["id"]:
                continue  # one row per engine (the table's key); the deployed version wins its engine
            rows = (v.get("evidence") or {}).get("backtest_rows") or []
            wape = ((v.get("metrics") or {}).get("rolling") or {}).get("wape")
            per = _origin_wape(rows)
            promoted = v["id"] == dep["id"]
            if promoted:  # the deployed version replaces a non-deployed one of the same engine
                cands = [c for c in cands if not (c[0] == h["prediction"] and c[1] == v["engine"])]
                origins = [o for o in origins if not (o[0] == h["prediction"] and o[1] == v["engine"])]
            seen.add(v["engine"])
            cands.append((h["prediction"], v["engine"], v["version_label"], promoted,
                          None if wape is None else 100 - 100 * float(wape), _rmse_pct(rows),
                          None if wape is None else 100 * float(wape), len(per), at))
            origins += [(h["prediction"], v["engine"], promoted, o, w) for o, w in sorted(per.items())]
    # sensitivities and Brent price cases need a deployed driver model; none is written for a model on its own history
    return {"model_candidate": cands, "backtest_origin": origins, "driver_sensitivity": [], "price_case": []}


def publish(tenant: tenancy.Tenant) -> dict[str, int]:
    """Replace the four tables in the organisation's warehouse in one transaction, as its writer role."""
    from .forecasts import writer_dsn  # noqa: PLC0415 — forecasts imports this module

    facts = model_facts(tenant.tenant_id)
    from auto_ontology.server.fpa.cockpit.forecasting import DDL  # noqa: PLC0415 — the tables' one definition

    tables = "\n".join(line for line in DDL.splitlines() if not line.startswith(("COMMENT ON", "CREATE SCHEMA")))
    with psycopg.connect(writer_dsn(tenant.catalog_database)) as c, c.cursor() as cur:
        cur.execute(tables)
        for t in ("model_candidate", "backtest_origin", "driver_sensitivity", "price_case"):
            cur.execute(f"DELETE FROM predictive.{t}")  # noqa: S608 — fixed table names
            cur.execute(f"COMMENT ON TABLE predictive.{t} IS %s".replace("%s", "'" + NOTE.replace("'", "''") + "'"))
        for r in facts["model_candidate"]:
            cur.execute("INSERT INTO predictive.model_candidate VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)", r)
        for r in facts["backtest_origin"]:
            cur.execute("INSERT INTO predictive.backtest_origin VALUES (%s,%s,%s,%s,%s)", r)
    return {k: len(v) for k, v in facts.items()}
