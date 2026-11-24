"""The FP&A finance views for an organisation that binds only Budgeting & FP&A's cockpit part (owner, 20 Nov 2026:
"koppel" — the widgets read the cockpit data the organisation has).

Such an organisation (Corvane) has no ledger part (``fpa/ledger.py``): no balance sheet, so the planning engine and
``fpa/tiles.py`` have nothing to read. Its figures are the cockpit dashboards' (``modules/budgeting_fpa/dashboards``),
read through the same pack engine and the same shared CTEs (``gl``, ``pl``, ``ver``), so a widget shows exactly the
figure the dashboard shows. This adapter computes nothing the dashboards do not, except the period bridge (budget to
actual by P&L line over the same CTEs) and the budget per entity (actual minus the dashboard's variance), both stated
on the result. A view the cockpit part cannot answer (cash, the balance sheet, budget control, open cases) is
NOT_READY with that reason, never a zero.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from auto_ontology.server.packs import dashboards as D
from auto_ontology.server.packs import tenantdb

from . import Ctx, Output, denied, not_ready

DASH = "fpa-executive"
ENGINE = "packs.dashboards@fpa-cockpit-1"
PROVENANCE = "warehouse-seeded"
# the widget's period → the cockpit pack's period (it offers the month and year to date)
PERIODS = {"month": "mom", "ytd": "ytd"}
KPI_LABEL = {"revenue_period": "Revenue", "ebitda_period": "EBITDA"}
TREND_TILE = {"revenue_months": "m_revenue", "ebitda_months": "m_ebitda"}
NO_LEDGER = ("This organisation's Budgeting & FP&A has the FP&A cockpit's data, without the ledger and balance sheet "
             "this view needs. Available from the cockpit data: {}.")
VERSIONS_SQL = """
SELECT (SELECT status FROM plan_version WHERE version_id = ver.bud) AS bud_status,
       (SELECT version_name FROM plan_version WHERE version_id = ver.bud) AS bud_name,
       (SELECT status FROM plan_version WHERE version_id = ver.le) AS le_status,
       (SELECT version_name FROM plan_version WHERE version_id = ver.le) AS le_name
  FROM ver
"""
SHORT_SQL = "SELECT entity_name, entity_short_name FROM legal_entity"
BRIDGE_SQL = """
WITH a AS (SELECT pl_line, sum(pl_amount_usd_m) AS act FROM gl
            WHERE fiscal_period BETWEEN :cur_start AND :cur_end GROUP BY 1),
     b AS (SELECT pl_line, sum(pl_amount_usd_m) AS bud FROM pl, ver
            WHERE version_id = ver.bud AND fiscal_period BETWEEN :cur_start AND :cur_end GROUP BY 1)
SELECT coalesce(a.pl_line, b.pl_line) AS pl_line, coalesce(a.act, 0) AS act, b.bud
  FROM a FULL JOIN b USING (pl_line)
 ORDER BY CASE coalesce(a.pl_line, b.pl_line) WHEN 'Revenue' THEN 1 WHEN 'Cost of sales' THEN 2
          WHEN 'Operating cost' THEN 3 WHEN 'G&A' THEN 4 ELSE 5 END, 1
"""


def only(tenant_id: str) -> bool:
    """The organisation binds Budgeting & FP&A's cockpit part and not its ledger part."""
    try:
        from modules._platform import registry  # noqa: PLC0415

        mod = registry.get("budgeting_fpa")
        return bool(mod and mod.binds(tenant_id, "cockpit") and not mod.binds(tenant_id, mod.main_part))
    except Exception:  # noqa: BLE001 — without the registry the ledger path answers (and says what is missing)
        return False


def versions(ctx: Ctx) -> dict[str, Any]:
    """The cockpit data's version (the warehouse catalogue) for the cache key."""
    try:
        return {"catalog": tenantdb.catalog_version(ctx.tenant.catalog_database)}
    except Exception as exc:  # noqa: BLE001
        return {"catalog": f"unavailable:{type(exc).__name__}"}


def _scope(ctx: Ctx) -> tuple[str | None, Output | None]:
    period = PERIODS.get(ctx.config.get("period", "ytd"))
    if period is None:
        return None, not_ready("This organisation's figures are read by month or year to date: pick one of those.")
    if ctx.config.get("entity", "all") not in (None, "all") or ctx.config.get("unit", "all") not in (None, "all"):
        return None, not_ready("The cockpit data is read for the whole group here: set entity and unit to all.")
    return period, None


def _dashboard(ctx: Ctx, period: str, only_tiles: frozenset[str]) -> tuple[dict[str, Any] | None, Output | None]:
    try:
        return D.dashboard(ctx.tenant, DASH, period, {}, ctx.user_id, only=only_tiles), None
    except HTTPException as exc:
        if exc.status_code == 404:
            return None, denied("This view is not open to your role.")
        return None, not_ready(str(exc.detail))


def _query(ctx: Ctx, period: str, sql: str) -> list[dict[str, Any]]:
    """A statement over the binding and the module's shared CTEs (as a dashboard tile reads), for this period."""
    from modules._platform import registry  # noqa: PLC0415

    pack = D.pack_for(ctx.tenant)
    values = D.tile_values(ctx.tenant, pack, period, {}, ctx.user_id)
    shared = registry.get("budgeting_fpa").shared_sql(ctx.tenant.tenant_id)
    return tenantdb.query(ctx.tenant.catalog_database, D.render(D.with_shared({"with": shared}, sql), values))


def _classes(ctx: Ctx, period: str) -> dict[str, Any]:
    """The value class of the budget and the forecast the dashboard compares with: a locked budget is the approved
    budget; a published latest estimate is the official forecast, any other a draft."""
    v = (_query(ctx, period, VERSIONS_SQL) or [{}])[0]
    return {
        "Budget": "APPROVED_BUDGET" if v.get("bud_status") in ("locked", "approved", "published") else "DRAFT",
        "Forecast": "OFFICIAL_FORECAST" if v.get("le_status") in ("published", "approved") else "DRAFT",
        "bud_name": v.get("bud_name"),
        "le_name": v.get("le_name"),
    }


def _base(ctx: Ctx, out: Output, dash: dict[str, Any] | None, tile: dict[str, Any] | None, ref: str) -> Output:
    w = (dash or {}).get("windows") or {}
    out.as_of = w.get("asof")
    out.actuals_cutoff = w.get("asof")
    out.currency = "USD"
    out.engine_version = ENGINE
    out.provenance_tier = PROVENANCE
    out.data_product_versions = {"finance.actuals": versions(ctx), "finance.plan": versions(ctx)}
    out.evidence_refs.append({"kind": "dashboard_tile", "ref": f"budgeting_fpa:{ref}",
                              "note": "read through the cockpit dashboards' engine (the same figures as the dashboard)"})
    for sl in (tile or {}).get("source_labels") or []:
        out.evidence_refs.append({"kind": "source", "ref": sl.get("table"), "label": sl.get("label")})
    out.resolved_scope = {"entity": "all", "unit": "all", "period": (dash or {}).get("period")}
    out.limitations.append("Read from the FP&A cockpit's data (the organisation has no ledger part): provenance tier "
                           "warehouse-seeded, no ETL run certifies the figures yet.")
    return out


def _status(out: Output) -> Output:
    drafty = any(s.get("value_class") in ("DRAFT", "SIMULATION") for s in out.series)
    out.data_status = "QUALIFIED" if (drafty or out.findings) else "READY"
    if drafty:
        out.limitations.append("Draft series are labelled as such: they are not an approved budget or an official "
                               "forecast.")
    return out


def _tile(dash: dict[str, Any], tile_id: str) -> dict[str, Any] | None:
    return next((t for t in dash.get("tiles") or [] if t.get("id") == tile_id), None)


# ----------------------------------------------------------------------------------------------- FIN-01


def run_kpi(ctx: Ctx) -> Output:
    kpi = ctx.config["kpi"]
    label = KPI_LABEL.get(kpi)
    if label is None:
        return not_ready(NO_LEDGER.format("revenue and EBITDA for the period"))
    period, no = _scope(ctx)
    if no:
        return no
    dash, no = _dashboard(ctx, period, frozenset({"kpis"}))
    if no:
        return no
    tile = _tile(dash, "kpis")
    row = next((r for r in (tile or {}).get("rows") or [] if r.get("label") == label), None)
    if row is None or row.get("value") is None:
        return not_ready(f"No posted {label.lower()} in the cockpit data for this period.")
    series = [{"name": "value", "value_class": "ACTUAL"}]
    if row.get("prev") is not None:
        series.append({"name": "prev", "value_class": "ACTUAL"})
    out = Output(data_status="READY", rows=[{**row, "metric_id": kpi, "value_class": "ACTUAL"}],
                 render={"tile_type": "kpis"}, title=label, value_class="ACTUAL", series=series)
    return _status(_base(ctx, out, dash, tile, f"{DASH}#kpis/{label}"))


# ----------------------------------------------------------------------------------------------- FIN-02


def run_trend(ctx: Ctx) -> Output:
    tile_id = TREND_TILE.get(ctx.config["view"])
    if tile_id is None:
        return not_ready(NO_LEDGER.format("revenue and EBITDA by month"))
    period, no = _scope(ctx)
    if no:
        return no
    dash, no = _dashboard(ctx, period, frozenset({tile_id}))
    if no:
        return no
    tile = _tile(dash, tile_id)
    if not tile or not tile.get("rows"):
        return Output(data_status="EMPTY", reason="Nothing to show for this period.")
    cls = _classes(ctx, period)
    vc = {"Actual": "ACTUAL", "Prior year": "ACTUAL", "Budget": cls["Budget"], "Forecast": cls["Forecast"]}
    rows = [{**r, "value_class": vc.get(str(r.get("series")), "CALCULATED")} for r in tile["rows"]]
    names = list(dict.fromkeys(str(r.get("series")) for r in rows))
    render = {"tile_type": "line", "x_type": "month", "format": tile.get("format") or "number", "order": names,
              "dashed": tile.get("dashed") or [n for n in names if n != "Actual"]}
    out = Output(data_status="READY", rows=rows, render=render, title=tile.get("title") or "",
                 subtitle=tile.get("subtitle"), series=[{"name": n, "value_class": vc.get(n, "CALCULATED")} for n in names])
    if cls["le_name"] and "Forecast" in names:
        out.plan_artifact_ref = f"plan_version:{cls['le_name']}"
    return _status(_base(ctx, out, dash, tile, f"{DASH}#{tile_id}"))


# ----------------------------------------------------------------------------------------------- FIN-03


def run_variance(ctx: Ctx) -> Output:
    if ctx.config["view"] != "ebitda_bridge":
        return not_ready(NO_LEDGER.format("the EBITDA bridge from budget to actual"))
    period, no = _scope(ctx)
    if no:
        return no
    dash, no = _dashboard(ctx, period, frozenset({"kpis"}))
    if no:
        return no
    lines = _query(ctx, period, BRIDGE_SQL)
    if not lines:
        return Output(data_status="EMPTY", reason="No posted P&L lines for this period.")
    if any(r.get("bud") is None for r in lines):
        return not_ready("The budget version has no line for every P&L line of this period: the bridge needs one.")
    cls = _classes(ctx, period)
    start = round(sum(float(r["bud"]) for r in lines), 2)
    end = round(sum(float(r["act"]) for r in lines), 2)
    rows = [{"step": "Budget EBITDA", "value": start, "kind": "start", "value_class": cls["Budget"]}]
    rows += [{"step": r["pl_line"], "value": round(float(r["act"]) - float(r["bud"]), 2), "kind": "delta",
              "value_class": "CALCULATED"} for r in lines]
    rows.append({"step": "Actual EBITDA", "value": end, "kind": "end", "value_class": "ACTUAL"})
    out = Output(data_status="READY", rows=rows, render={"tile_type": "waterfall", "format": "number"},
                 title="EBITDA: from budget to actual",
                 subtitle=f"{dash.get('period_label') or period}: actual − budget by P&L line, USD m",
                 series=[{"name": "Budget EBITDA", "value_class": cls["Budget"]},
                         {"name": "Line effects (actual − budget)", "value_class": "CALCULATED"},
                         {"name": "Actual EBITDA", "value_class": "ACTUAL"}])
    residual = round(start + sum(r["value"] for r in rows if r["kind"] == "delta") - end, 2)
    out.control_state = "PASS" if abs(residual) <= 0.01 else "WARN"
    if abs(residual) > 0.01:
        out.findings.append({"code": "BRIDGE_RESIDUAL", "residual": residual,
                             "detail": "budget + line effects does not tie to actual EBITDA"})
    out.limitations.append("Each step is the period's posted P&L line minus the same line in the budget version "
                           f"({cls['bud_name'] or 'the year’s budget'}).")
    return _status(_base(ctx, out, dash, _tile(dash, "kpis"), f"{DASH}#bridge/period"))


# ----------------------------------------------------------------------------------------------- FIN-04


def run_contribution(ctx: Ctx) -> Output:
    if ctx.config["view"] != "ebitda_by_unit":
        return not_ready(NO_LEDGER.format("EBITDA by entity against budget"))
    period, no = _scope(ctx)
    if no:
        return no
    dash, no = _dashboard(ctx, period, frozenset({"by_entity"}))
    if no:
        return no
    tile = _tile(dash, "by_entity")
    src = [r for r in (tile or {}).get("rows") or [] if r.get("current") is not None]
    if not src:
        return Output(data_status="EMPTY", reason="No posted EBITDA by entity for this period.")
    cls = _classes(ctx, period)
    # the short name the dashboards show where a card is narrow (legal_entity.entity_short_name)
    short = {r["entity_name"]: r["entity_short_name"] for r in _query(ctx, period, SHORT_SQL) if r.get("entity_short_name")}
    # the dashboard row is the entity's actual EBITDA (current) and actual minus budget (value): budget = the difference;
    # an entity without a budget variance has no budget here (FF-V-04: never read as 0, which drew budget = actual)
    rows = [{"label": short.get(r["label"], r["label"]), "value": round(float(r["current"]), 2),
             "prev": None if r.get("value") is None else round(float(r["current"]) - float(r["value"]), 2),
             "value_class": "ACTUAL"} for r in src]
    rows.sort(key=lambda r: -r["value"])
    # a dumbbell (design system, batch 2): each entity's actual against its budget, the gap in colour by meaning
    out = Output(data_status="READY", rows=rows,
                 render={"tile_type": "dumbbell", "format": "number", "better": "up", "prev_label": "budget"},
                 title="EBITDA by entity", subtitle=f"Actual, {dash.get('period_label') or period} · against budget",
                 value_class="ACTUAL",
                 series=[{"name": "value", "value_class": "ACTUAL"}, {"name": "prev", "value_class": cls["Budget"]}])
    out.limitations.append("The budget per entity is the dashboard's actual minus its variance against the budget "
                           "version, for the same months.")
    no_budget = [r["label"] for r in rows if r["prev"] is None]
    if no_budget:
        out.findings.append({"code": "NO_BUDGET", "detail": f"No budget variance for {', '.join(no_budget)}: shown "
                                                            "without a budget, never as budget = actual"})
    return _status(_base(ctx, out, dash, tile, f"{DASH}#by_entity"))
