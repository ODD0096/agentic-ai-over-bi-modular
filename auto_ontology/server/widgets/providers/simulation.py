"""Scenario Simulation as governed widget providers (spec 01 §9, slice SIM-G): PLAN-02 Driver Library & Impact,
PLAN-03 Scenario Comparison, RISK-01 Sensitivity / Tornado.

Each reads the organisation's **most recently frozen, usable baseline** (``fpa_simulation_baseline``: a person chose
its version when they froze it; a blocked or stale one is skipped and said so) and computes nothing of its own: PLAN-02
lists the driver catalog with its binding, PLAN-03 re-runs each scenario's current revision on that frozen input through
the façade (the same figures as ``/api/simulation/v1/scenarios/compare``), RISK-01 reads the latest recorded one-way
sensitivity run. Every row is ``SIMULATION`` (or the baseline's own class); a partial fiscal year is shown under its
window label and never as a full year. Access is re-checked on every call (module, ``fpa:read``, data scope); figures
are per legal entity, so an entity scope sees its entity and a business-unit-only scope sees none.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from auto_ontology.server.fpa import data
from auto_ontology.server.fpa import scope as sc

from . import Ctx, Output, denied, not_ready

ENGINE = "simulation-facade-v1"


def _sim() -> Any:
    from auto_ontology.server.simulation import baseline, drivers, flags, service, store  # noqa: PLC0415

    return baseline, drivers, flags, service, store


def versions(ctx: Ctx) -> dict[str, Any]:
    tid = ctx.tenant.tenant_id
    try:
        _b, _d, _f, _s, store = _sim()
        latest = store.q(
            "SELECT id, base_hash FROM fpa_simulation_baseline WHERE tenant_id=%s ORDER BY created_at DESC LIMIT 1",
            (tid,),
            one=True,
        )
        runs = store.q(
            "SELECT count(*) AS n, max(created_at) AS at FROM fpa_scenario_run WHERE tenant_id=%s "
            "AND baseline_id IS NOT NULL",
            (tid,),
            one=True,
        )
        revs = store.q(
            "SELECT count(*) AS n FROM fpa_scenario_revision WHERE tenant_id=%s",
            (tid,),
            one=True,
        )
        return {
            "baseline": latest and latest["id"],
            "base_hash": latest and latest["base_hash"],
            "runs": runs["n"],
            "runs_at": str(runs["at"]),
            "revisions": revs["n"],
        }
    except Exception as exc:  # noqa: BLE001 — an unreadable version is part of the key, never a guess
        return {"unavailable": type(exc).__name__}


def _reader(ctx: Ctx) -> tuple[sc.Scope | None, set[str] | None, Output | None]:
    _b, _d, flags, _s, _st = _sim()
    if not flags.enabled():
        return (
            None,
            None,
            not_ready("Scenario simulation is switched off (FF_SIMULATION_V1=0)."),
        )
    t = ctx.tenant
    if not t.has_module("budgeting_fpa"):
        return (
            None,
            None,
            denied("Budgeting & FP&A is not switched on for your organisation."),
        )
    s = sc.of(t.tenant_id, ctx.user_id)
    if "fpa:read" not in s.perms or s.empty:
        return (
            None,
            None,
            denied("You have no FP&A data scope yet: ask your administrator for one."),
        )
    if s.all:
        allowed = None
    else:
        allowed = set(s.allowed_entities(data.hierarchy(t.tenant_id)))
        if not allowed:
            return (
                None,
                None,
                denied(
                    "Simulated statements are per legal entity; your FP&A scope is business units only."
                ),
            )
    ent = ctx.config.get("entity", "all")
    if ent not in (None, "all") and allowed is not None and ent not in allowed:
        return None, None, denied("That entity is outside your FP&A data scope.")
    return s, allowed, None


def _baseline(ctx: Ctx) -> tuple[dict[str, Any] | None, Output | None]:
    """The baseline people are working on: the one of the most recent scenario revision or run, else the most recently
    frozen one. A blocked baseline is never used; a stale one is shown with a finding."""
    _b, _d, _f, _s, store = _sim()
    tid = ctx.tenant.tenant_id
    active = store.q(
        """SELECT baseline_id FROM (
               SELECT baseline_id, created_at FROM fpa_scenario_revision WHERE tenant_id=%s
               UNION ALL SELECT baseline_id, created_at FROM fpa_scenario_run WHERE tenant_id=%s
                         AND baseline_id IS NOT NULL) x ORDER BY created_at DESC LIMIT 1""",
        (tid, tid),
        one=True,
    )
    row = None
    if active:
        row = store.q(
            "SELECT * FROM fpa_simulation_baseline WHERE tenant_id=%s AND id=%s AND status <> 'BLOCKED'",
            (tid, active["baseline_id"]),
            one=True,
        )
    if row is None:
        row = store.q(
            "SELECT * FROM fpa_simulation_baseline WHERE tenant_id=%s AND status <> 'BLOCKED' "
            "ORDER BY created_at DESC LIMIT 1",
            (tid,),
            one=True,
        )
    if row is None:
        return None, not_ready(
            "No simulation baseline yet: freeze one from a forecast version in the scenario inspector "
            "(Planning & Performance)."
        )
    return row, None


def _common(ctx: Ctx, out: Output, row: dict[str, Any], s: sc.Scope) -> Output:
    baseline, _d, _f, service, _st = _sim()
    stale = service.baseline_stale(ctx.tenant.tenant_id, row)
    out.actuals_cutoff = row["actuals_cutoff"]
    out.currency = row["reporting_currency"]
    out.as_of = str(row["created_at"])
    out.engine_version = ENGINE
    out.plan_artifact_ref = f"{row['source_plan_id']} ({row['source_plan_status']})"
    out.provenance_tier = ((row["refs"] or {}).get("closed_actuals_ref") or {}).get(
        "provenance_tier"
    )
    out.metric_versions = {
        k: v
        for k, v in ((row["versions"] or {}).get("metrics") or {}).items()
        if isinstance(v, int)
    }
    out.data_product_versions = {
        "simulation.baseline": {
            "id": row["id"],
            "base_hash": row["base_hash"],
            "source_fingerprint": row["source_fingerprint"],
        }
    }
    out.evidence_refs += [
        {
            "kind": "definition",
            "ref": f"baseline:{row['id']}",
            "label": f"Baseline {row['id']}",
            "text": f"{baseline.BRIDGE_LABEL if row['basis'] != 'APPROVED_OUTLOOK' else 'Released outlook'} · "
            f"actual through {baseline.month_label(row['actuals_cutoff'])} · coverage {row['coverage']}",
        },
        {
            "kind": "source",
            "ref": f"fpa_plan:{row['source_plan_id']}",
            "label": f"Version {row['source_plan_id']}",
        },
    ]
    out.limitations += list(row["limitations"] or [])
    out.resolved_scope = {**s.public(), "entity": ctx.config.get("entity", "all")}
    if stale["stale"]:
        out.findings.append(
            {
                "code": "BASELINE_STALE",
                "detail": f"The baseline's sources changed: {stale['reason']}",
            }
        )
    return out


# ----------------------------------------------------------------------------------------------- PLAN-02


def run_drivers(ctx: Ctx) -> Output:
    s, allowed, no = _reader(ctx)
    if no:
        return no
    row, no = _baseline(ctx)
    if no:
        return no
    baseline, drivers, _f, service, _st = _sim()
    inp = baseline.frozen_input(row)
    ent = ctx.config.get("entity", "all")
    scope_ents = allowed if ent in (None, "all") else {ent}
    cat = drivers.catalog(
        ctx.tenant.tenant_id, s, inp, scope_ents, row["reporting_currency"]
    )
    show = ctx.config.get("view", "bound")
    first = (row["periods_reported_covered"] or row["periods_calculated"])[0]
    names = _entity_names(ctx.tenant.tenant_id)
    rows = []
    for d in cat:
        if show == "bound" and d["binding_status"] != "BOUND":
            continue
        v = d["baseline_values"].get(first)
        rows.append(
            {
                "driver": d["business_name"],
                "driver_ref": d["driver_ref"],
                "entity": names.get(d["entity_id"], d["entity_id"]) if d["entity_id"] else "All entities",
                "unit": d["physical_unit"],
                "value": v,
                "range": _range_text(d["range"]["min"], d["range"]["max"]),
                "binding": d["binding_status"],
                "engine": "Bound" if d["binding_status"] == "BOUND" else "Register only",
                "affects": ", ".join(_metric_word(m) for m in d["metric_refs"]) or "—",
                "value_class": "DRAFT" if v is not None else None,
            }
        )
    out = Output(
        data_status="READY" if rows else "EMPTY",
        rows=rows,
        render={
            "tile_type": "table",
            "columns": [
                {"key": "driver", "label": "Driver"},
                {"key": "entity", "label": "Entity"},
                {
                    "key": "value",
                    "label": f"{baseline.month_label(first)}",
                    "format": "number2",
                },
                {"key": "unit", "label": "Unit"},
                {"key": "range", "label": "Valid range"},
                {"key": "engine", "label": "Engine"},
                {"key": "affects", "label": "Moves"},
            ],
        },
        title="Driver library & impact",
        subtitle=f"{sum(d['binding_status'] == 'BOUND' for d in cat)} engine-bound, "
        f"{sum(d['binding_status'] == 'UNBOUND' for d in cat)} register-only drivers · values of "
        f"{baseline.month_label(first)} in the baseline version",
        value_class="DRAFT",
        series=[{"name": "baseline value", "value_class": "DRAFT"}],
        reason=None if rows else "No driver in your scope.",
    )
    out.limitations.append(
        "Register-only drivers (e.g. Brent, production) move no simulated figure: they are listed "
        "as UNBOUND with their source."
    )
    out = _common(ctx, out, row, s)
    out.data_status = "QUALIFIED" if rows else out.data_status
    return out


# ----------------------------------------------------------------------------------------------- PLAN-03


def run_compare(ctx: Ctx) -> Output:
    s, allowed, no = _reader(ctx)
    if no:
        return no
    row, no = _baseline(ctx)
    if no:
        return no
    _b, _d, _f, service, store = _sim()
    scen = store.q(
        "SELECT id FROM fpa_scenario WHERE tenant_id=%s AND baseline_id=%s AND status <> 'withdrawn' "
        "ORDER BY created_at LIMIT %s",
        (ctx.tenant.tenant_id, row["id"], service.MAX_COMPARE),
    )
    visible = []
    for x in scen:  # a group-wide scenario is not shown to an entity scope (it would reveal other entities' changes)
        try:
            service._check_revision_scope(
                service._revision(ctx.tenant.tenant_id, x["id"], None), allowed
            )  # noqa: SLF001
            visible.append(x)
        except HTTPException:
            continue
    scen = visible
    if not scen:
        return _common(
            ctx,
            not_ready(
                "No scenario on this baseline in your scope yet: create Conservative, Base or "
                "Stretch in the scenario inspector."
            ),
            row,
            s,
        )
    ent = ctx.config.get("entity", "all")
    entity = None if ent in (None, "all") else ent
    if entity is None and allowed is not None:
        entity = sorted(allowed)[0]
    try:
        cmp = service.compare(
            ctx.tenant.tenant_id,
            ctx.user_id,
            {
                "items": [{"scenario_id": x["id"]} for x in scen],
                "baseline_id": row["id"],
                "entity_id": entity,
            },
        )
    except HTTPException as exc:
        d = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
        if exc.status_code in (403, 404):
            return denied(d.get("message") or "Not in your scope.")
        return not_ready(d.get("message") or "The comparison could not be made.")
    kpi = ctx.config.get("kpi", "ebitda")
    base_col = cmp["columns"][0]
    base_k = next(k for k in base_col["kpis"] if k["kpi"] == kpi)
    rows = []
    for col in cmp["columns"][1:]:
        k = next(x for x in col["kpis"] if x["kpi"] == kpi)
        rows.append(
            {
                "label": col["label"],
                "value": k["scenario"]["covered"],
                "prev": base_k["baseline"]["covered"],
                "scenario_id": col["scenario_id"],
                "revision": col["revision"],
                "feasible": col["constraint_feasible"],
                "status": col["status"],
                "result_hash": col["result_hash"],
                "value_class": "SIMULATION",
            }
        )
    out = Output(
        data_status="QUALIFIED",
        rows=rows,
        render={
            "tile_type": "bars",
            "format": "pct" if base_k["unit"] == "percent" else "money",
            "better": "up",
            "prev_label": "baseline",
        },
        title=f"Scenario comparison · {base_k['label']}",
        subtitle=f"{base_k['window_label']} · each scenario against the baseline (tick)"
        + (f" · {entity}" if entity else " · group"),
        value_class="SIMULATION",
        series=[
            {"name": "value", "value_class": "SIMULATION"},
            {
                "name": "prev",
                "value_class": "DRAFT"
                if row["basis"] != "APPROVED_OUTLOOK"
                else "OFFICIAL_FORECAST",
            },
        ],
    )
    if base_k["status"] == "UNAVAILABLE":
        out.limitations.append(base_k["reason"])
    out.limitations.append(
        "Simulations: not an approved budget, target or official forecast. Scenarios are compared, "
        "not ranked."
    )
    out.evidence_refs += [
        {
            "kind": "definition",
            "ref": f"{c['key']}",
            "label": c["label"],
            "text": f"result {c['result_hash'][:12]}",
        }
        for c in cmp["columns"][1:]
    ]
    return _common(ctx, out, row, s)


# ----------------------------------------------------------------------------------------------- RISK-01


def run_sensitivity(ctx: Ctx) -> Output:
    s, allowed, no = _reader(ctx)
    if no:
        return no
    if allowed is not None:
        return denied(
            "The sensitivity reads group figures: it needs a group-wide FP&A scope."
        )
    row, no = _baseline(ctx)
    if no:
        return no
    _b, _d, _f, _s, store = _sim()
    run = store.q(
        "SELECT * FROM fpa_scenario_run WHERE tenant_id=%s AND baseline_id=%s AND mode='SENSITIVITY' "
        "ORDER BY created_at DESC LIMIT 1",
        (ctx.tenant.tenant_id, row["id"]),
        one=True,
    )
    if not run:
        return _common(
            ctx,
            not_ready(
                "No sensitivity run on this baseline yet: run a one-way sensitivity in the "
                "scenario inspector."
            ),
            row,
            s,
        )
    res = run["result"]
    kpi = ctx.config.get("kpi") or res["sort_kpi"]
    if kpi not in res["kpis"]:
        kpi = res["sort_kpi"]
    rows = []
    for r in res["rows"]:
        k = r["kpis"][kpi]
        rows.append(
            {
                "label": f"{r['driver_id']} +{r['pct']:g} %",
                "value": k["impact_high"],
                "value_class": "SIMULATION",
            }
        )
        rows.append(
            {
                "label": f"{r['driver_id']} −{r['pct']:g} %",
                "value": k["impact_low"],
                "value_class": "SIMULATION",
            }
        )
    out = Output(
        data_status="QUALIFIED",
        rows=rows,
        render={"tile_type": "bars", "format": "money", "better": "up", "sort": "none"},
        title=f"Sensitivity · {kpi.replace('_', ' ')}",
        subtitle=f"{res.get('window_label', '')} · change against the baseline per driver shock (run {run['id']})",
        value_class="SIMULATION",
        series=[{"name": "value", "value_class": "SIMULATION"}],
    )
    out.evidence_refs.append(
        {
            "kind": "definition",
            "ref": f"run:{run['id']}",
            "label": f"Run {run['id']}",
            "text": f"result {run['result_hash'][:12]} · scenario {run['scenario_id'] or 'none'}",
        }
    )
    out.limitations.append(
        "A shock's impact is a full engine run; impacts of different drivers are not additive when "
        "they share a formula (price × volume)."
    )
    return _common(ctx, out, row, s)


_METRIC_WORDS = {"ebitda": "EBITDA", "ebit": "EBIT", "net_debt": "Net debt", "net_profit": "Net profit", "cash": "Cash",
                 "revenue": "Revenue", "depreciation": "Depreciation", "opex": "Opex", "cost_of_sales": "Cost of sales",
                 "personnel_cost": "Personnel cost", "gross_profit": "Gross profit", "headcount": "Headcount",
                 "ebitda_margin": "EBITDA margin"}


def _metric_word(m: str) -> str:
    return _METRIC_WORDS.get(m, m.replace("_", " ").capitalize())


def _range_text(lo: float | None, hi: float | None) -> str:
    """A driver's valid range in words: 0 – 100, at least 0, at most 5, or not set."""
    def n(x: float) -> str:
        return f"{x:g}"

    if lo is not None and hi is not None:
        return f"{n(lo)} – {n(hi)}"
    if lo is not None:
        return f"at least {n(lo)}"
    if hi is not None:
        return f"at most {n(hi)}"
    return "not set"


def _entity_names(tenant_id: str) -> dict[str, str]:
    """Legal entity names by id from the contract (display only; ids stay the keys)."""
    try:
        from auto_ontology.server.fpa import data  # noqa: PLC0415

        return {k: v.get("entity_name") or k for k, v in data.hierarchy(tenant_id)["entities"].items()}
    except Exception:  # noqa: BLE001 — a name lookup never fails the widget
        return {}
