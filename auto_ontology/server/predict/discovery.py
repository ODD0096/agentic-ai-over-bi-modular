"""Ontology-driven prediction discovery.

The model reads the tenant's catalog (tables, columns, business descriptions from the ontology) and proposes
candidates: forecast targets (a business measure over time) and classification targets (an entity reaching a state).
It may only propose; it never selects a target because a column is numeric, and its feasibility guess is not shown as
feasibility. Every proposed table and column is checked against the catalog, then feasibility is measured on the
data (history length, gaps, events), against the tenant's configurable screening rule.
"""

from __future__ import annotations

import logging
from typing import Any, Literal

import pandas as pd
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from auto_ontology.server import tenancy
from auto_ontology.server.packs import tenantdb
from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output

from . import dataset, store

logger = logging.getLogger(__name__)


class ForecastProposal(BaseModel):
    name: str = Field(description="Short business name, e.g. 'Monthly oil production'")
    business_definition: str = Field(description="What exactly is predicted, in business words, with its unit and grain")
    table: str = Field(description="schema.table from the list")
    date_column: str
    measure_column: str
    aggregation: Literal["sum", "avg", "count"]
    semantics: Literal["flow", "stock"] = Field(description="stock: a balance at a date (never add across dates); flow: an amount per period")
    per_day: bool = Field(description="True when the business reads it as an average per day (e.g. barrels per day)")
    unit: str
    horizon_months: int = Field(ge=1, le=24)
    business_value: str
    use: str = Field(description="planning, early warning, budgeting, operations ...")
    risk_class: Literal["low", "medium", "high"] = Field(description="how material a wrong forecast would be")
    risks: str
    validation_method: str


class ClassificationProposal(BaseModel):
    name: str
    business_definition: str
    table: str
    entity_column: str
    date_column: str
    state_column: str
    positive_values: list[str]
    horizon_months: int = Field(ge=1, le=24)
    business_value: str
    risk_class: Literal["low", "medium", "high"]
    risks: str


class Discovery(BaseModel):
    forecasts: list[ForecastProposal] = Field(description="At most 8, the most valuable first, from different source systems")
    classifications: list[ClassificationProposal] = Field(description="At most 2; empty when the data has no entity panel")


SYSTEM = """You find prediction opportunities in an organisation's data for its business leaders.
The organisation: {brief}.

Rules:
- Propose a target only when it has a clear business definition, a horizon and a use. Never propose a column just
  because it is numeric. Never propose identifiers, codes, coordinates or technical columns.
- Prefer measures the business already reports. Use only tables and columns listed below, exactly as written.
- A stock is a balance at a date (outstanding, inventory, exposure): semantics "stock", never added across dates.
  A flow is an amount per day or event (production, revenue, cost): semantics "flow".
- Classification: only when a table holds the same entity at several dates with a state column (e.g. a status,
  a stage, a rating); the target is the entity reaching a state within the horizon.
- Be honest about risk: a model that would steer money, safety or regulatory reporting is high risk.

Tables:
{schema}"""


def _feasibility_forecast(database: str, target: dict[str, Any], settings: dict[str, Any], horizon: int = 6,
                          spec_cfg: dict[str, Any] | None = None) -> tuple[dict[str, Any], str]:
    """Measure the history, then pre-test the target: the baselines and a few fast models on rolling backtests, checked
    against the acceptance criteria. "feasible" means a model already met them; otherwise a recommendation says why
    not and what the business can do."""
    df, info = dataset.series(database, target)
    n = len(df)
    if n == 0:
        feas = {"periods": 0, "note": "No rows."}
        return {**feas, "recommendation": recommend("insufficient", feas, target, settings)}, "insufficient"
    full = pd.period_range(df["period"].min(), df["period"].max(), freq="M")
    gaps = len(full) - n
    v = df["value"].astype(float)
    cv = float(v.std() / abs(v.mean())) if v.mean() else None
    status = ("insufficient" if n < settings["hard_min_periods"] else "below_screening_rule" if n < settings["min_history_periods"] else "feasible")
    feas = {"periods": n, "first_period": df["period"].min().date().isoformat(), "last_period": df["period"].max().date().isoformat(),
            "missing_periods": gaps, "coefficient_of_variation": cv, "availability_column": target.get("availability_column"),
            "screening_rule": settings["min_history_periods"], "hard_minimum": settings["hard_min_periods"],
            "dropped_partial_period": info.get("dropped_partial_period")}
    # the pre-test horizon leaves room for rolling origins and a holdout: at most 6 months, at most a sixth of the history
    h_test = max(1, min(horizon, 6, n // 6))
    if status != "insufficient" and n >= 2 * h_test + 8:
        # the engines read months on the calendar: a missing month is filled by interpolation for the pre-test (recorded)
        cal, imputation = dataset.calendar(df, "impute")
        if imputation["periods"]:
            feas["pretest_imputed_periods"] = imputation["periods"]
        # without a specification the pre-test checks the organisation's quality policy (the settings carry it)
        from . import policy

        from . import engines

        # AutoGluon joins the pre-test only when the organisation switched it on and the series is long enough
        automl = engines.automl_state(n, bool(settings.get("automl_pretest")))
        feas["pretest"] = pretest(cal, h_test, spec_cfg or {"acceptance": {k: settings[k] for k in policy.ACCEPTANCE_KEYS if k in settings}},
                                  automl=automl)
        tested = bool(feas["pretest"].get("models"))
        if status == "feasible" and tested and not feas["pretest"]["passes"]:
            status = "below_criteria"
        if not tested:
            feas["pretest"]["note"] = "No model could be backtested on this history in the pre-test; the full experiment will tell."
    feas["recommendation"] = recommend(status, feas, target, settings)
    return feas, status


def history_tail(df: pd.DataFrame, months: int = 36) -> dict[str, Any]:
    """The last `months` measured periods of a target series, for the small history line on a scan card. Measured
    values only: a missing month stays missing (no interpolation)."""
    tail = df.sort_values("period").tail(months)
    return {"periods": [p.date().isoformat() for p in tail["period"]],
            "values": [None if pd.isna(v) else float(v) for v in tail["value"]],
            "total_periods": len(df)}


def history(database: str, target: dict[str, Any], months: int = 36) -> dict[str, Any]:
    """The measured monthly series of a forecast target (`dataset.series`), its last `months` periods."""
    df, _ = dataset.series(database, target)
    if df.empty:
        return {"periods": [], "values": [], "total_periods": 0}
    return history_tail(df, months)


PRETEST_ENGINES = ("auto_ets", "auto_arima", "gbm_lags")


def pretest(df: pd.DataFrame, horizon: int, spec_cfg: dict[str, Any], automl: dict[str, Any] | None = None) -> dict[str, Any]:
    """Quick backtest at discovery: the two baselines and three fast candidate engines, against the acceptance criteria;
    AutoGluon too when its state is ready (`engines.automl_state`), on a bounded number of origins. AutoGluon's state
    — and why it did not run or failed — is part of the result."""
    from . import engines, pipeline

    res: dict[str, Any] = {}
    for e in ("naive", "seasonal_naive", *PRETEST_ENGINES):
        try:
            res[e] = engines.backtest(e, df, horizon)
        except Exception as exc:  # noqa: BLE001 — an engine that cannot run on this history is skipped
            logger.info("pre-test %s skipped: %s", e, exc)
    ag = dict(automl or {"state": "off", "detail": "AutoML is not part of this pre-test."})
    candidates = list(PRETEST_ENGINES)
    if ag.get("state") == "ready":
        bt = engines.backtest("autogluon", df, horizon, max_origins=engines.AUTOML_PRETEST_ORIGINS)
        fails = bt.get("failures") or []
        if bt["rolling"].get("wape") is None:
            timeout = any("Timeout" in f for f in fails)
            ag.update(state="timeout" if timeout else "failed",
                      detail=("A fit went past the worker's time budget: " if timeout else "No origin could be fitted: ")
                      + (fails[0] if fails else "no result."))
        else:
            res["autogluon"] = bt
            candidates.append("autogluon")
            ag.update(state="tested", origins=len(bt["per_origin"]),
                      detail=f"Tested on the last {len(bt['per_origin'])} rolling origin(s) (the other engines use up to 6, so "
                             "its error is over fewer months) and the same holdout, point-in-time gate, baselines and "
                             "criteria."
                             + (f" {len(fails)} fit(s) failed: {fails[0]}" if fails else ""))
    bls = [(e, res[e]) for e in ("naive", "seasonal_naive") if e in res and res[e]["rolling"].get("wape") is not None]
    if not bls:
        return {"passes": False, "note": "No baseline could be backtested on this history.", "models": [], "automl": ag}
    b_name, best_bl = min(bls, key=lambda x: x[1]["rolling"]["wape"])
    models = []
    for e in candidates:
        if e not in res:
            continue
        acc = pipeline.acceptance(spec_cfg, {"backtest": res[e]}, best_bl)
        models.append({"engine": e, "wape": res[e]["rolling"].get("wape"), "holdout_wape": res[e]["holdout"].get("wape"),
                       "passes": acc["all_pass"], "failed": [c["criterion"] for c in acc["criteria"] if not c["pass"]]})
    models.sort(key=lambda m: (not m["passes"], m["wape"] if m["wape"] is not None else 9))
    best = models[0] if models else None
    return {"passes": bool(best and best["passes"]), "automl": ag, "baseline": b_name, "baseline_wape": best_bl["rolling"]["wape"],
            "baseline_holdout_wape": best_bl["holdout"].get("wape"), "best": best, "models": models, "horizon": horizon,
            "note": f"Quick pre-test at discovery, {horizon} months ahead on rolling backtests; the full experiment adds more engines, explanations and robustness."}


def _months_after(last: str, k: int) -> str:
    p = pd.Period(last[:7], freq="M") + k
    return p.strftime("%b %Y")


def recommend(status: str, feas: dict[str, Any], target: dict[str, Any], settings: dict[str, Any]) -> str | None:
    """What the business can do about a target that is not (yet) a good forecast, from what was measured. No model."""
    n = feas.get("periods") or 0
    src = f"{target.get('table')}.{target.get('measure_column') or target.get('state_column') or ''}"
    if status == "insufficient":
        if n == 0:
            return f"There is no usable history in {src}. Check with the data owner that the source is loaded, or pick a related measure that is."
        need = settings["hard_min_periods"]
        return (f"Only {n} months of history, below the minimum of {need}. Options: keep collecting until "
                f"{_months_after(str(feas.get('last_period')), need - n)}, forecast a broader total (all sites, a quarter) "
                f"that has more history, or plan with a judgemental estimate from the business in the meantime.")
    if status == "below_screening_rule":
        need = settings["min_history_periods"]
        return (f"{n} months of history, below the screening rule of {need}: a forecast is possible with a written reason, "
                f"but it becomes more reliable from {_months_after(str(feas.get('last_period')), need - n)}."
                + (f" Fill the {feas['missing_periods']} missing months first." if feas.get("missing_periods") else ""))
    if status == "below_criteria":
        pt = feas.get("pretest") or {}
        best = pt.get("best") or {}
        bl = "last month's value" if pt.get("baseline") == "naive" else "the same month last year"
        failed = " ".join(best.get("failed") or [])
        msg = (f"No model met the acceptance criteria in the pre-test. A simple rule ({bl}) already forecasts this with "
               f"{(pt.get('baseline_wape') or 0) * 100:.1f}% error; the best model reached {(best.get('wape') or 0) * 100:.1f}%. ")
        if "Holdout" in failed:
            msg += ("The last months behave differently from the history: check with the business whether something changed "
                    "(a new contract, a reorganisation, a one-off) before trusting a model. ")
        elif "Rolling WAPE" in failed:
            msg += "The series is too smooth or too noisy for a model to add much. "
        if "covers" in failed:
            msg += "The model's uncertainty band is not yet reliable. "
        msg += ("Options: use the simple rule as the planning number, add a driver the business already plans (activity, "
                "volumes, headcount, prices) to the data, forecast a broader total or a shorter horizon.")
        return msg
    if feas.get("missing_periods"):
        return f"Fill the {feas['missing_periods']} missing months in {src} before relying on the forecast."
    return None


def _feasibility_class(database: str, target: dict[str, Any], settings: dict[str, Any] | None = None) -> tuple[dict[str, Any], str]:
    e, d, s = (dataset._q(target[k]) for k in ("entity_column", "date_column", "state_column"))
    t = dataset._qt(target["table"])
    rows = tenantdb.query(database, f"SELECT count(DISTINCT {e}) AS entities, count(DISTINCT {d}) AS dates, count(*) AS n FROM {t}")
    vals = tenantdb.query(database, f"SELECT CAST({s} AS VARCHAR) AS v, count(*) AS n FROM {t} GROUP BY 1 ORDER BY 2 DESC")
    r = rows[0] if rows else {}
    pos = sum(int(x["n"]) for x in vals if str(x["v"]) in {str(p) for p in target["positive_values"]})
    status = "feasible" if (r.get("dates") or 0) >= 6 and pos >= 30 and (r.get("entities") or 0) >= 50 else "insufficient"
    rec = None
    if status == "insufficient":
        shown = ", ".join(str(x["v"]) for x in vals[:6])
        if pos < 30:
            rec = (f"Only {pos} rows have the state {', '.join(map(str, target['positive_values']))} (values seen: {shown}). "
                   "Confirm with the business which status values mean the event, or start with a forecast of the related "
                   "volume (hours, counts) instead.")
        elif (r.get("entities") or 0) < 50:
            rec = f"Only {r.get('entities')} entities: too few to learn who reaches the state; forecast the total count instead."
        else:
            rec = "Too few dates to learn from; collect more history."
    else:
        rec = "Classification targets are measured but trainable in the next release; until then, forecast the related count."
    return ({"entities": r.get("entities"), "dates": r.get("dates"), "rows": r.get("n"), "positive_rows": pos,
             "state_values": vals[:12], "recommendation": rec}, status)


def discover(tenant: tenancy.Tenant, actor: str) -> list[dict[str, Any]]:
    cfg = store.settings(tenant.tenant_id)
    db = tenant.catalog_database
    llm = get_llm_client(max_tokens=4096)
    msg = [SystemMessage(content=SYSTEM.format(brief=tenant.domain_brief, schema=tenantdb.schema_text(db, max_tables=80))),
           HumanMessage(content="Propose the prediction opportunities, most valuable first.")]
    out = invoke_with_structured_output(llm, msg, Discovery)
    if out is None:
        raise RuntimeError("The model returned no proposals")
    version = tenantdb.catalog_version(db)
    made = []
    # a target already open as a candidate or already configured is not proposed again
    known = {(r["t"] or "").lower() for r in store.q(
        """SELECT lower(target->>'table') || '.' || lower(coalesce(target->>'measure_column', target->>'state_column', '')) AS t
             FROM pi_candidate WHERE tenant_id=%s AND status='candidate'
           UNION SELECT lower(config->'target'->>'table') || '.' || lower(coalesce(config->'target'->>'measure_column', ''))
             FROM pi_spec WHERE tenant_id=%s""", (tenant.tenant_id, tenant.tenant_id))}
    skipped = 0
    todo = []
    for p in out.forecasts[:8]:
        if f"{p.table}.{p.measure_column}".lower() in known:
            skipped += 1
            continue
        todo.append(p)

    def assess(p: ForecastProposal) -> tuple[ForecastProposal, dict[str, Any], dict[str, Any], str]:
        target = {"kind": "forecast", "table": p.table, "date_column": p.date_column, "measure_column": p.measure_column,
                  "aggregation": p.aggregation, "semantics": p.semantics, "per_day": p.per_day, "unit": p.unit, "grain": "month"}
        try:
            target = dataset.check_target(db, target)
            feas, status = _feasibility_forecast(db, target, cfg, horizon=min(p.horizon_months, 12))
        except Exception as exc:  # noqa: BLE001 — a proposal the catalog or data cannot back is recorded as rejected
            feas, status = {"rejected": str(exc), "recommendation": "The proposed table or column does not exist as described; "
                            "ask the data owner or define the target by hand."}, "rejected"
        return p, target, feas, status

    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=3) as pool:
        for p, target, feas, status in pool.map(assess, todo):
            made.append(_save(tenant, actor, "forecast", p.name, p.business_definition, target, p.model_dump(), feas, status, version))
    for p in out.classifications[:2]:
        if f"{p.table}.{p.state_column}".lower() in known:
            skipped += 1
            continue
        target = {"kind": "classification", "table": p.table, "entity_column": p.entity_column, "date_column": p.date_column,
                  "state_column": p.state_column, "positive_values": p.positive_values, "grain": "month"}
        try:
            target = dataset.check_target(db, {**target, "aggregation": "count"})
            feas, status = _feasibility_class(db, target, cfg)
        except Exception as exc:  # noqa: BLE001
            feas, status = {"rejected": str(exc)}, "rejected"
        made.append(_save(tenant, actor, "classification", p.name, p.business_definition, target, p.model_dump(), feas, status, version))
    store.audit(tenant.tenant_id, actor, "discover", "candidate", None, {"proposed": len(made), "already_known": skipped})
    return made


def _save(tenant, actor, kind, name, definition, target, proposal, feas, status, version) -> dict[str, Any]:  # noqa: ANN001
    row = store.q(
        """INSERT INTO pi_candidate (tenant_id, kind, name, business_definition, target, proposal, feasibility,
                                     feasibility_status, discovered_by, catalog_version)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
        (tenant.tenant_id, kind, name, definition, store.j(target), store.j(proposal), store.j(feas), status, actor, version), one=True)
    return row


def manual(tenant: tenancy.Tenant, actor: str, name: str, definition: str, target: dict[str, Any], horizon: int = 6,
           risk_class: str = "medium") -> dict[str, Any]:
    """A target defined by a person instead of proposed by the model: checked against the catalog and measured the same way."""
    cfg = store.settings(tenant.tenant_id)
    db = tenant.catalog_database
    target = dataset.check_target(db, {**target, "kind": "forecast", "grain": "month"})
    feas, status = _feasibility_forecast(db, target, cfg, horizon=min(horizon, 12))
    proposal = {"source": "manual", "horizon_months": horizon, "risk_class": risk_class, "business_value": definition,
                "risks": "Defined by a person; review like any other target.", "use": "planning", "validation_method": "Rolling-origin backtests and a holdout"}
    row = _save(tenant, actor, "forecast", name, definition, target, proposal, feas, status, tenantdb.catalog_version(db))
    store.audit(tenant.tenant_id, actor, "candidate_defined", "candidate", row["id"], {"table": target["table"]})
    return row
