"""The FP&A cockpit's forecast engine run: the predictions in ``fpa_store.forecast_series`` through the existing engines
(``predict.engines``: model router, rolling-origin backtests with the point-in-time gate, fit), written to the
``predictive`` schema the cockpit's contract reads (model_candidate, backtest_origin, driver_sensitivity, price_case).

    python -m auto_ontology.server.fpa.cockpit.forecasting --tenant corvane_energy_group

These are engine results of a demo run, not an approved governance outcome: nothing here approves, deploys or
publishes a forecast. Promotion below is a documented selection rule (PROMOTION_RULE), recorded as such.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd

from auto_ontology.server.fpa.cockpit import scenario
from auto_ontology.server.predict import dataset, engines

logger = logging.getLogger(__name__)

# Budgeting & FP&A, its cockpit part (owner, 20 Nov 2026: the FP&A cockpit merged into the module)
MODULE = "budgeting_fpa"
PART = "cockpit"
H = 12  # the next twelve months (owner, 19 Nov 2026: train on the earlier years, test on the last, forecast the next)
GROUP_EBITDA = "Group EBITDA"
# Scenario Planning's own model (owner, 19 Nov 2026: "improve the model"): the same driver engine fitted on the next
# twelve months, so a what-if moves the rolling year and next year's budget, not only the two open months. A what-if
# tool, not a forecast: it is never written to the forecast tables or a plan version.
SCENARIO_H = 12

Read = Callable[[str], list[dict[str, Any]]]

# Promotion rule (a selection rule for this demo run, not an approval):
#  - a prediction with drivers promotes the driver model (gbm_drivers): Scenario Planning needs a model that reacts to
#    drivers, so the promoted model need not be the best back-test scorer;
#  - these predictions promote a named engine (their series have no driver model in this run's design);
#  - anything else promotes the lowest rolling WAPE.
PROMOTE_NAMED = {
    "Upstream production": "gbm_lags",
    "Refining & Marketing EBITDA": "auto_arima",
}
PROMOTION_RULE = (
    "driver-capable predictions promote gbm_drivers (Scenario Planning needs a model that reacts to "
    "drivers; the promoted model need not be the best scorer); Upstream production promotes gbm_lags; "
    "Refining & Marketing (R&M) EBITDA promotes auto_arima; otherwise the lowest rolling WAPE"
)

DEMO_NOTE = "Engine results of a demo forecast run (fpa.cockpit.forecasting), not an approved governance outcome."

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)?$")

# a driver's unit from its value column's suffix (the driver table states no unit column)
_UNITS = [
    ("_usd_bbl", "USD/bbl"),
    ("_usd_mmbtu", "USD/MMBtu"),
    ("_kboe_d", "kboe/d"),
    ("_kbd", "kb/d"),
    ("_kb_d", "kb/d"),
    ("_kbbl_d", "kbbl/d"),
    ("_mmscf_d", "MMscf/d"),
    ("_usd_m", "USD m"),
    ("_pct", "%"),
    ("usd_eur", "EUR per USD"),
    ("eur_usd", "USD per EUR"),
    ("_index", "index"),
    ("index", "index"),
]


def unit_of(column: str) -> str:
    c = column.lower()
    return next((u for suf, u in _UNITS if c.endswith(suf)), column)


def _ident(x: str) -> str:
    if not _IDENT.match(x or ""):
        raise ValueError(f"Not a plain table or column name: {x!r}")
    return x


# ----------------------------------------------------------------------------------------------- reading


def binding_with(tenant_id: str) -> str:
    """The organisation's binding of the cockpit contract (one CTE per entity)."""
    from modules._platform import registry  # noqa: PLC0415

    mod = registry.get(MODULE)
    b = mod.binding(tenant_id) if mod and mod.binds(tenant_id, PART) else None
    if not b or not b.get("with"):
        raise LookupError(f"{tenant_id} has no {MODULE} {PART} data binding")
    return str(b["with"]).strip().rstrip(",")


def bound(binding: str, sql: str) -> str:
    """The statement with the binding's CTEs in front (the contract's entity names resolve to the tenant's tables)."""
    body = sql.strip()
    if re.match(r"(?i)^with\s", body):
        return f"WITH {binding},\n" + body[5:]
    return f"WITH {binding}\n{body}"


def _date_column(read: Read, table: str) -> str:
    schema, name = table.split(".", 1) if "." in table else ("public", table)
    rows = read(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = '"
        + schema
        + "' AND table_name = '"
        + name
        + "' AND data_type IN ('date', 'timestamp without time zone', 'timestamp with time zone') "
        "ORDER BY ordinal_position"
    )
    if not rows:
        raise LookupError(f"{table} has no date column")
    return str(rows[0]["column_name"])


def predictions(read: Read, binding: str) -> list[dict[str, Any]]:
    """The predictions and their drivers, from the contract's forecast_series and forecast_driver."""
    series = read(
        bound(
            binding,
            "SELECT prediction, entity_id, measure, series_table, value_column, unit "
            "FROM forecast_series ORDER BY prediction",
        )
    )
    drivers = read(
        bound(
            binding,
            "SELECT prediction, driver_label, driver_table, date_column, value_column, aggregation "
            "FROM forecast_driver ORDER BY prediction, driver_label",
        )
    )
    for s in series:
        s["drivers"] = [d for d in drivers if d["prediction"] == s["prediction"]]
    return series


def monthly(
    read: Read,
    table: str,
    value_column: str,
    date_column: str | None = None,
    aggregation: str = "avg",
) -> pd.Series:
    table, value_column = _ident(table), _ident(value_column)
    dcol = _ident(date_column or _date_column(read, table))
    agg = "sum" if str(aggregation).lower() == "sum" else "avg"
    rows = read(
        f"SELECT date_trunc('month', {dcol})::date AS period, {agg}({value_column})::float8 AS value "
        f"FROM {table} WHERE {value_column} IS NOT NULL GROUP BY 1 ORDER BY 1"
    )
    return pd.Series(
        [float(r["value"]) for r in rows],
        index=pd.to_datetime([str(r["period"])[:10] for r in rows]),
        dtype=float,
    )


def frame(read: Read, pred: dict[str, Any]) -> pd.DataFrame:
    """The engines' frame for one prediction: period, value, available_at (month end: a month is known when it closes),
    imputed, and one ``drv:<label>`` column per driver. Driver months are aligned on the target's months; a driver month
    missing after its first value carries its last value forward (never back-filled); months before every driver has a
    value are left out, as ``dataset.with_drivers`` does."""
    y = monthly(read, pred["series_table"], pred["value_column"], aggregation="sum")
    df = pd.DataFrame({"period": y.index, "value": y.to_numpy()})
    df["available_at"] = [p + pd.offsets.MonthEnd(0) for p in df["period"]]
    df["imputed"] = False
    for d in pred["drivers"]:
        s = monthly(
            read,
            d["driver_table"],
            d["value_column"],
            d.get("date_column"),
            d.get("aggregation") or "avg",
        )
        df = df.merge(
            pd.DataFrame({"period": s.index, f"drv:{d['driver_label']}": s.to_numpy()}),
            on="period",
            how="left",
        )
        df[f"drv:{d['driver_label']}"] = df[f"drv:{d['driver_label']}"].ffill()
    dcols = [c for c in df.columns if c.startswith("drv:")]
    if dcols:
        complete = df[dcols].notna().all(axis=1).to_numpy()
        df = df.iloc[
            int(np.argmax(complete)) if complete.any() else len(df) :
        ].reset_index(drop=True)
    df, _ = dataset.calendar(df, "impute")
    return df


def year_context(
    read: Read, binding: str, last_month: date, h: int = H
) -> dict[str, Any]:
    """This year's actual EBITDA by month (the posted GL lines with their P&L sign), the budget and the two newest latest
    estimates by month (plan lines), and which months are closed and which the model forecasts."""
    y = last_month.year
    closed = [date(y, m, 1).isoformat() for m in range(1, last_month.month + 1)]
    open_m = [
        (pd.Timestamp(last_month) + pd.offsets.MonthBegin(k)).date().isoformat()
        for k in range(1, h + 1)
    ]
    actual = {
        str(r["m"])[:10]: float(r["v"])
        for r in read(
            bound(
                binding,
                (
                    "SELECT date_trunc('month', fiscal_period)::date AS m, sum(pl_amount_usd_m)::float8 AS v FROM gl_line "
                    f"WHERE extract(year FROM fiscal_period) = {y} AND fiscal_period <= DATE '{last_month.isoformat()}' + INTERVAL '1 month - 1 day' "
                    "GROUP BY 1"
                ),
            )
        )
    }
    ver = read(
        bound(
            binding,
            (
                f"SELECT (SELECT version_id FROM plan_version WHERE version_type = 'budget' AND fiscal_year = {y} ORDER BY status_date DESC LIMIT 1) AS bud, "
                f"(SELECT version_id FROM plan_version WHERE version_type = 'latest_estimate' AND fiscal_year = {y} ORDER BY status_date DESC LIMIT 1) AS le, "
                f"(SELECT version_id FROM plan_version WHERE version_type = 'latest_estimate' AND fiscal_year = {y} ORDER BY status_date DESC OFFSET 1 LIMIT 1) AS le_prev"
            ),
        )
    )[0]
    plan: dict[str, dict[str, float]] = {"bud": {}, "le": {}, "le_prev": {}}
    ids = {k: ver.get(k) for k in plan}
    names: dict[str, str] = {}
    wanted = [str(v).replace("'", "''") for v in ids.values() if v]
    if wanted:
        lst = ", ".join(f"'{v}'" for v in wanted)
        for r in read(
            bound(
                binding,
                (
                    "SELECT version_id, date_trunc('month', fiscal_period)::date AS m, sum(pl_amount_usd_m)::float8 AS v FROM plan_line "
                    f"WHERE version_id IN ({lst}) AND extract(year FROM fiscal_period) = {y} GROUP BY 1, 2"
                ),
            )
        ):
            for k, vid in ids.items():
                if vid == r["version_id"]:
                    plan[k][str(r["m"])[:10]] = float(r["v"])
        names = {
            str(r["version_id"]): str(r["version_name"])
            for r in read(
                bound(
                    binding,
                    (
                        f"SELECT version_id, version_name FROM plan_version WHERE version_id IN ({lst})"
                    ),
                )
            )
        }
    return {
        "year": y,
        "closed_months": closed,
        "open_months": open_m,
        "actual": actual,
        "budget": plan["bud"],
        "le": plan["le"],
        "le_prev": plan["le_prev"],
        "versions": {
            k: (
                {"version_id": v, "version_name": names.get(str(v), str(v))}
                if v
                else None
            )
            for k, v in ids.items()
        },
    }


# ----------------------------------------------------------------------------------------------- artifact


def artifact_path(tenant_id: str) -> Path:
    """The promoted Group EBITDA driver model, in the predict data volume (survives rebuilds)."""
    d = dataset.DATA_ROOT / tenant_id / MODULE / PART
    d.mkdir(parents=True, exist_ok=True)
    return d / "group_ebitda_gbm_drivers.pkl"


def meta_path(tenant_id: str) -> Path:
    return artifact_path(tenant_id).with_suffix(".json")


def scenario_artifact_path(tenant_id: str) -> Path:
    """Scenario Planning's twelve-month driver model (``fit_scenario_model``)."""
    return artifact_path(tenant_id).with_name("group_ebitda_gbm_drivers_12m.pkl")


def scenario_meta_path(tenant_id: str) -> Path:
    return scenario_artifact_path(tenant_id).with_suffix(".json")


# ----------------------------------------------------------------------------------------------- the run


def _rmse_pct(rows: list[dict[str, Any]]) -> float | None:
    if not rows:
        return None
    a = np.array([r["actual"] for r in rows], dtype=float)
    f = np.array([r["forecast"] for r in rows], dtype=float)
    return float(
        math.sqrt(float(np.mean((f - a) ** 2)))
        / max(float(np.mean(np.abs(a))), 1e-9)
        * 100
    )


def promoted_engine(pred: dict[str, Any], results: dict[str, dict[str, Any]]) -> str:
    """PROMOTION_RULE."""
    named = PROMOTE_NAMED.get(pred["prediction"])
    if named and named in results:
        return named
    if pred["drivers"] and "gbm_drivers" in results:
        return "gbm_drivers"
    return min(results, key=lambda k: results[k]["rolling"]["wape"])


def run_prediction(
    read: Read, pred: dict[str, Any], log: Callable[[str], None] = print
) -> dict[str, Any]:
    df = frame(read, pred)
    cat = [
        e for e in engines.engine_catalog(len(df), len(pred["drivers"])) if e.available
    ]
    results: dict[str, dict[str, Any]] = {}
    for e in cat:
        bt = engines.backtest(e.id, df, H)
        if not bt["rolling"]:
            log(
                f"  {pred['prediction']} · {e.id}: no usable back-test origins, left out"
            )
            continue
        results[e.id] = bt
        log(
            f"  {pred['prediction']} · {e.id}: WAPE {bt['rolling']['wape'] * 100:.2f}% over {len(bt['per_origin'])} origins"
        )
    if not results:
        raise RuntimeError(f"No engine produced a back-test for {pred['prediction']}")
    return {
        "prediction": pred,
        "frame": df,
        "results": results,
        "promoted": promoted_engine(pred, results),
    }


DDL = f"""
CREATE SCHEMA IF NOT EXISTS predictive;
CREATE TABLE IF NOT EXISTS predictive.model_candidate (
    prediction text NOT NULL, engine text NOT NULL, model_version text NOT NULL, promoted boolean NOT NULL,
    accuracy_pct double precision, rmse_pct double precision, wape_pct double precision, n_origins integer,
    run_at timestamptz NOT NULL, PRIMARY KEY (prediction, engine, run_at));
CREATE TABLE IF NOT EXISTS predictive.backtest_origin (
    prediction text NOT NULL, engine text NOT NULL, promoted boolean NOT NULL, origin_month date NOT NULL,
    wape_pct double precision, PRIMARY KEY (prediction, engine, origin_month));
CREATE TABLE IF NOT EXISTS predictive.driver_sensitivity (
    prediction text NOT NULL, driver_label text NOT NULL, unit text, sd double precision, latest double precision,
    effect_plus_1sd double precision, effect_minus_1sd double precision, PRIMARY KEY (prediction, driver_label));
CREATE TABLE IF NOT EXISTS predictive.price_case (
    case_label text PRIMARY KEY, brent_usd_bbl double precision, ebitda_fy_usd_m double precision,
    vs_base_usd_m double precision);
COMMENT ON SCHEMA predictive IS '{DEMO_NOTE}';
COMMENT ON TABLE predictive.model_candidate IS '{DEMO_NOTE} One row per engine per prediction: rolling-origin back-test, horizon {H}; accuracy_pct = 100 - WAPE. promoted follows the selection rule in code: {PROMOTION_RULE}.';
COMMENT ON TABLE predictive.backtest_origin IS '{DEMO_NOTE} WAPE of each candidate at each rolling back-test origin.';
COMMENT ON TABLE predictive.driver_sensitivity IS '{DEMO_NOTE} Promoted Group EBITDA driver model: change in the open months total EBITDA (USD m) for +1 / -1 standard deviation of one driver, the others at their last value.';
COMMENT ON TABLE predictive.price_case IS '{DEMO_NOTE} FY Group EBITDA = posted actual to date + the promoted driver model for the open months at three Brent prices (history P10, latest, history P90).';
"""


def write(
    dsn: str,
    runs: list[dict[str, Any]],
    sens: list[dict[str, Any]],
    cases: list[dict[str, Any]],
    run_at: datetime,
) -> None:
    """Replace the demo run's rows in one transaction (each run supersedes the previous one)."""
    import psycopg  # noqa: PLC0415

    mv = f"demo-run {run_at:%Y-%m-%d %H:%M} UTC"
    with psycopg.connect(dsn) as c, c.cursor() as cur:
        cur.execute(DDL)
        for t in (
            "model_candidate",
            "backtest_origin",
            "driver_sensitivity",
            "price_case",
        ):
            cur.execute(f"DELETE FROM predictive.{t}")
        for r in runs:
            name = r["prediction"]["prediction"]
            for eng, bt in r["results"].items():
                wape = bt["rolling"]["wape"] * 100
                cur.execute(
                    "INSERT INTO predictive.model_candidate VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        name,
                        eng,
                        mv,
                        eng == r["promoted"],
                        100 - wape,
                        _rmse_pct(bt["rows"]),
                        wape,
                        len(bt["per_origin"]),
                        run_at,
                    ),
                )
                for o in bt["per_origin"]:
                    cur.execute(
                        "INSERT INTO predictive.backtest_origin VALUES (%s,%s,%s,%s,%s)",
                        (name, eng, eng == r["promoted"], o["origin"], o["wape"] * 100),
                    )
        for s in sens:
            cur.execute(
                "INSERT INTO predictive.driver_sensitivity VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (
                    GROUP_EBITDA,
                    s["label"],
                    s["unit"],
                    s["sd"],
                    s["last"],
                    s["effect_plus_1sd"],
                    s["effect_minus_1sd"],
                ),
            )
        for p in cases:
            cur.execute(
                "INSERT INTO predictive.price_case VALUES (%s,%s,%s,%s)",
                (
                    p["case_label"],
                    p["brent_usd_bbl"],
                    p["ebitda_fy_usd_m"],
                    p["vs_base_usd_m"],
                ),
            )


def price_cases(model: Any, actual_to_date: float, h: int = H) -> list[dict[str, Any]]:
    """FY EBITDA at three Brent prices: history P10, the last value, history P90 (the other drivers at their last
    value): actual to date plus the model's open months."""
    brent = next(
        (s for s in scenario.driver_stats(model) if "brent" in s["label"].lower()), None
    )
    if brent is None:
        return []
    base = actual_to_date + sum(scenario.predict_open(model, h))
    out = []
    for label, price in (
        ("Low · P10", brent["p10"]),
        ("Base · latest", brent["last"]),
        ("High · P90", brent["p90"]),
    ):
        fy = actual_to_date + sum(
            scenario.predict_open(model, h, {brent["label"]: price})
        )
        out.append(
            {
                "case_label": label,
                "brent_usd_bbl": price,
                "ebitda_fy_usd_m": fy,
                "vs_base_usd_m": fy - base,
            }
        )
    return out


def run(tenant_id: str, log: Callable[[str], None] = print) -> dict[str, Any]:
    import psycopg  # noqa: PLC0415
    from psycopg.rows import dict_row  # noqa: PLC0415

    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenant = next((t for t in tenancy.all_tenants() if t.tenant_id == tenant_id), None)
    db = tenant.catalog_database if tenant else tenant_id
    dsn = tenancy._dsn(db)  # noqa: SLF001
    binding = binding_with(tenant_id)

    def read(sql: str) -> list[dict[str, Any]]:
        with psycopg.connect(dsn, row_factory=dict_row) as c:
            c.read_only = True
            return list(c.execute(sql).fetchall())

    # the result tables first: the binding names them, so every bound read needs them to exist
    with psycopg.connect(dsn) as c:
        c.execute(DDL)
    run_at = datetime.now(timezone.utc).replace(microsecond=0)
    runs = [run_prediction(read, p, log) for p in predictions(read, binding)]
    g = next((r for r in runs if r["prediction"]["prediction"] == GROUP_EBITDA), None)
    sens: list[dict[str, Any]] = []
    cases: list[dict[str, Any]] = []
    if g is None or g["promoted"] != "gbm_drivers":
        log(
            "Group EBITDA has no promoted driver model: no sensitivity, price cases or scenario artifact"
        )
    else:
        df = g["frame"]
        y = pd.Series(
            df["value"].to_numpy(dtype=float), index=pd.DatetimeIndex(df["period"])
        )
        dcols = [c for c in df.columns if c.startswith("drv:")]
        model, _ = engines.fit_predict(
            "gbm_drivers", y, H, df[dcols].reset_index(drop=True)
        )
        path = artifact_path(tenant_id)
        engines.save(model, str(path))
        last = y.index.max().date()
        units = {
            d["driver_label"]: unit_of(d["value_column"])
            for d in g["prediction"]["drivers"]
        }
        # the sensitivity and the price cases are about this fiscal year: its open months only
        h_fy = 12 - last.month
        sens = [
            {**s, "unit": units.get(s["label"], "")}
            for s in scenario.sensitivity(model, h_fy)
        ]
        ctx = year_context(read, binding, last, h_fy)
        act = sum(ctx["actual"].get(m, 0.0) for m in ctx["closed_months"])
        cases = price_cases(model, act, h_fy)
        meta = {
            "prediction": GROUP_EBITDA,
            "engine": "gbm_drivers",
            "run_at": run_at.isoformat(),
            "last_month": last.isoformat(),
            "horizon": h_fy,  # the what-if panel reads the fiscal year's open months
            "form": model.form,
            "note": DEMO_NOTE,
            "drivers": [
                {
                    "label": d["driver_label"],
                    "table": d["driver_table"],
                    "column": d["value_column"],
                    "unit": units[d["driver_label"]],
                }
                for d in g["prediction"]["drivers"]
            ],
            "backtest": {
                "wape_pct": g["results"]["gbm_drivers"]["rolling"]["wape"] * 100,
                "n_origins": len(g["results"]["gbm_drivers"]["per_origin"]),
            },
        }
        meta_path(tenant_id).write_text(json.dumps(meta, indent=2))
        log(f"Saved the Group EBITDA driver model to {path}")
    write(dsn, runs, sens, cases, run_at)
    return {
        "run_at": run_at.isoformat(),
        "predictions": {r["prediction"]["prediction"]: r["promoted"] for r in runs},
        "sensitivity": len(sens),
        "price_cases": len(cases),
    }


def fit_scenario_model(
    tenant_id: str, log: Callable[[str], None] = print
) -> dict[str, Any]:
    """Fit Scenario Planning's twelve-month Group EBITDA driver model (``SCENARIO_H``) on the same series and drivers
    as the forecast run, back-test it at that horizon (rolling origins, the engines' own point-in-time gate) and save
    it with its record. Writes nothing to the forecast tables."""
    import psycopg  # noqa: PLC0415
    from psycopg.rows import dict_row  # noqa: PLC0415

    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenant = next((t for t in tenancy.all_tenants() if t.tenant_id == tenant_id), None)
    dsn = tenancy._dsn(tenant.catalog_database if tenant else tenant_id)  # noqa: SLF001
    binding = binding_with(tenant_id)

    def read(sql: str) -> list[dict[str, Any]]:
        with psycopg.connect(dsn, row_factory=dict_row) as c:
            c.read_only = True
            return list(c.execute(sql).fetchall())

    pred = next(
        (p for p in predictions(read, binding) if p["prediction"] == GROUP_EBITDA), None
    )
    if pred is None or not pred["drivers"]:
        raise RuntimeError("Group EBITDA has no drivers: no scenario model")
    df = frame(read, pred)
    bt = engines.backtest("gbm_drivers", df, SCENARIO_H)
    y = pd.Series(
        df["value"].to_numpy(dtype=float), index=pd.DatetimeIndex(df["period"])
    )
    dcols = [c for c in df.columns if c.startswith("drv:")]
    model, _ = engines.fit_predict(
        "gbm_drivers", y, SCENARIO_H, df[dcols].reset_index(drop=True)
    )
    path = scenario_artifact_path(tenant_id)
    engines.save(model, str(path))
    units = {d["driver_label"]: unit_of(d["value_column"]) for d in pred["drivers"]}
    meta = {
        "prediction": GROUP_EBITDA,
        "engine": "gbm_drivers",
        "run_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "last_month": y.index.max().date().isoformat(),
        "horizon": SCENARIO_H,
        "form": model.form,
        "note": "Scenario Planning's twelve-month driver model: a what-if tool, not an approved forecast.",
        "drivers": [
            {
                "label": d["driver_label"],
                "table": d["driver_table"],
                "column": d["value_column"],
                "unit": units[d["driver_label"]],
            }
            for d in pred["drivers"]
        ],
        "backtest": {
            "wape_pct": bt["rolling"]["wape"] * 100 if bt["rolling"] else None,
            "n_origins": len(bt["per_origin"]),
            "horizon": SCENARIO_H,
        },
    }
    scenario_meta_path(tenant_id).write_text(json.dumps(meta, indent=2))
    log(
        f"Saved the twelve-month scenario model to {path} (back-test WAPE {meta['backtest']['wape_pct']})"
    )
    return meta


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Run the FP&A cockpit's forecast engines for an organisation (demo run)."
    )
    ap.add_argument("--tenant", required=True)
    ap.add_argument(
        "--scenario-only",
        action="store_true",
        help="fit only Scenario Planning's twelve-month driver model (the forecast tables stay as they are)",
    )
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING)
    print(
        json.dumps(
            fit_scenario_model(args.tenant) if args.scenario_only else run(args.tenant),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
