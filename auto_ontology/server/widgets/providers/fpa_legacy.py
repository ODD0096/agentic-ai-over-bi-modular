"""The FP&A finance views as governed widget providers (Step 02 S2-C; FIN-01…04, PLAN-03).

The legacy Budgeting & FP&A *presentation* is switched off (``fpa/legacy.py``), but its tile computations in
``fpa/tiles.py`` stay the calculation authority for these views. This adapter calls them exactly as the dashboard
engine did (``tiles.tiles(tenant, reader, dashboard, values)``: the same readers, scope narrowing and engine runs) and
takes out one tile — or, for FIN-01, one row of a composite ``kpis`` tile. It computes no figure of its own: it adds
the access checks, the value class of every series, the cutoff, versions and evidence, and turns the legacy
"nothing to draw" message into a typed status (NOT_READY / EMPTY), never a zero.

Access, every call: the module is on for the organisation; the reader holds ``fpa:read`` and an FP&A data scope; the
legacy dashboard's audience (``fpa/overview.allowed``) includes them; an entity or business unit asked for is inside
their scope (a request outside it is ACCESS_DENIED, never silently widened or narrowed to nothing).
"""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from auto_ontology.server.fpa import data, model, overview, store as fstore, tiles
from auto_ontology.server.fpa import scope as sc

from . import Ctx, Output, denied, fpa_cockpit, not_ready

log = logging.getLogger(__name__)

MODULE = "budgeting_fpa"
ENGINE = "fpa.tiles@legacy-adapter-1"
PROVENANCE = "warehouse-seeded"  # Step 01 §5.3: until an ETL run proves more (docs/data/DATA_FOUNDATION_SPEC.md)
# the legacy dashboard behind each view and its FP&A audience key (overview.allowed); None: any FP&A dashboard
DASH_KEY: dict[str, str | None] = {
    "planning": "planning",
    "budget-control": "budget_control",
    "actuals-variance": "actuals_variance",
    "fpa-overview": None,
}
VIEW_SOURCE: dict[str, tuple[str, str]] = {
    "revenue_path": ("fpa-overview", "revenue_path"),
    "ebitda_path": ("planning", "ebitda_path"),
    "cash_path": ("planning", "cash_path"),
    "revenue_months": ("actuals-variance", "revenue_months"),
    "ebitda_months": ("actuals-variance", "ebitda_months"),
    "ebitda_bridge": ("actuals-variance", "ebitda_bridge"),
    "open_cases": ("actuals-variance", "open_cases"),
    "ebitda_by_unit": ("actuals-variance", "ebitda_by_unit"),
    "available_by_unit": ("budget-control", "available_by_unit"),
    "scenario_ebitda": ("planning", "scenario_ebitda"),
}
FORECAST = "FORECAST"  # resolved to OFFICIAL_FORECAST or DRAFT from the working forecast's status
KPI_CLASS: dict[str, str] = {
    "revenue_period": "ACTUAL",
    "ebitda_period": "ACTUAL",
    "booked": "ACTUAL",
    "approved": "APPROVED_BUDGET",
    "committed": "CALCULATED",
    "available": "CALCULATED",
    "open_cases": "CALCULATED",
    "reconciled": "CALCULATED",
    "target_gap": "DRAFT",
    "revenue_fy": FORECAST,
    "ebitda_fy": FORECAST,
    "ebitda_margin": FORECAST,
    "min_cash": FORECAST,
}
# a legacy KPI that is a registered metric over the same rows: reconciled with the metric registry (S02-R-07)
KPI_METRIC = {"revenue_period": "revenue", "ebitda_period": "ebitda"}
SERIES_CLASS = {
    "Actual": "ACTUAL",
    "Cash": "ACTUAL",
    "Last year": "ACTUAL",
    "Budget": "APPROVED_BUDGET",
    "Forecast": FORECAST,
    "Forecast cash": FORECAST,
    "Minimum cash": "CALCULATED",
}
RENDER_KEYS = (
    "type",
    "format",
    "order",
    "dashed",
    "x_type",
    "better",
    "prev_label",
    "center_label",
    "caption",
    "columns",
    "series",
    "sort",
    "span",
    "period_independent",
)
_memo: dict[str, tuple[float, dict[str, Any]]] = {}
_memo_lock = threading.Lock()
_inflight: dict[str, threading.Lock] = {}
MEMO_TTL = 60.0


def kpi_source(kpi: str) -> str | None:
    """The legacy dashboard whose ``kpis`` tile computes this KPI (the most specific one; generated from the code)."""
    from auto_ontology.server.widgets import migration  # noqa: PLC0415

    dashes = migration.kpi_rows().get(kpi) or []
    specific = [d for d in dashes if d != "fpa-overview"]
    return (specific or dashes or [None])[0]


# ----------------------------------------------------------------------------------------------- versions


def _plans_digest(tenant_id: str) -> str:
    rows = fstore.q(
        "SELECT id, kind, status, version FROM fpa_plan WHERE tenant_id=%s ORDER BY id",
        (tenant_id,),
    )
    return hashlib.sha256(repr([tuple(r.values()) for r in rows]).encode()).hexdigest()[
        :16
    ]


def _binding_digest(tenant_id: str) -> str:
    p = (
        Path(__file__).resolve().parents[4]
        / "modules"
        / MODULE
        / "data"
        / "bindings"
        / f"{tenant_id}.yaml"
    )
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16] if p.exists() else "none"


def versions(ctx: Ctx) -> dict[str, Any]:
    """The source versions a result depends on (part of the cache key, §8.5); cheap reads only."""
    tid = ctx.tenant.tenant_id
    out: dict[str, Any] = {}
    for k, fn in (
        ("cutoff", lambda: data.cutoff(tid)),
        ("plans", lambda: _plans_digest(tid)),
        ("binding", lambda: _binding_digest(tid)),
        ("metrics", lambda: _metric_versions(ctx)),
        ("cockpit", lambda: fpa_cockpit.versions(ctx) if fpa_cockpit.only(tid) else None),
    ):
        try:
            out[k] = fn()
        except Exception as exc:  # noqa: BLE001 — an unreadable version is part of the key, never a guess
            out[k] = f"unavailable:{type(exc).__name__}"
    return out


def _metric_versions(ctx: Ctx) -> dict[str, int]:
    from auto_ontology.server.metrics import registry  # noqa: PLC0415

    org = registry.for_tenant(ctx.tenant)
    out = {}
    for m in ctx.definition.get("required_metric_refs") or []:
        v = org.current(m["metric_id"])
        if v is not None:
            out[m["metric_id"]] = v.version
    return out


# ----------------------------------------------------------------------------------------------- access and reading


def _reader(ctx: Ctx, dash: str) -> tuple[sc.Scope | None, Output | None]:
    t = ctx.tenant
    if not t.has_module(MODULE):
        return None, denied(
            "Budgeting & FP&A is not switched on for your organisation."
        )
    s = sc.of(t.tenant_id, ctx.user_id)
    if "fpa:read" not in s.perms or s.empty:
        return None, denied(
            "You have no FP&A data scope yet: ask your administrator for one."
        )
    key = DASH_KEY.get(dash)
    try:
        mine = overview.allowed(t.tenant_id, s)
    except Exception:  # noqa: BLE001 — an audience that cannot be read is a deny
        log.warning("FP&A audience unreadable for %s", t.tenant_id, exc_info=True)
        return None, denied("Your access to this view could not be read.")
    if (key is None and not mine) or (key is not None and key not in mine):
        return None, denied("This view is not open to your role.")
    ent, unit = ctx.config.get("entity", "all"), ctx.config.get("unit", "all")
    if ent not in (None, "all") or unit not in (None, "all"):
        try:
            h = data.hierarchy(t.tenant_id)
        except data.NeedsSetup as exc:
            return None, not_ready(str(exc))
        if unit not in (None, "all") and (
            unit not in h["bus"] or not s.allows(bu_id=unit, h=h)
        ):
            return None, denied("That business unit is outside your FP&A data scope.")
        if ent not in (None, "all") and (
            ent not in h["entities"] or not s.allows(entity_id=ent, h=h)
        ):
            return None, denied("That entity is outside your FP&A data scope.")
    return s, None


def _scope_public(s: sc.Scope, ctx: Ctx) -> dict[str, Any]:
    return {
        **s.public(),
        "entity": ctx.config.get("entity", "all"),
        "unit": ctx.config.get("unit", "all"),
    }


def legacy_dashboard(ctx: Ctx, dash: str) -> dict[str, Any]:
    """The legacy dashboard's tiles for this reader, exactly as the dashboard engine computed them (memoised for a
    minute per entitlement, values and source versions)."""
    from auto_ontology.server.widgets import access  # noqa: PLC0415

    values = {
        "period": ctx.config.get("period", "ytd"),
        "entity": ctx.config.get("entity", "all"),
        "unit": ctx.config.get("unit", "all"),
    }
    s = sc.of(ctx.tenant.tenant_id, ctx.user_id)
    key = repr(
        (
            ctx.tenant.tenant_id,
            access.entitlement_digest(ctx.tenant.tenant_id, ctx.user_id, s.public()),
            dash,
            sorted(values.items()),
            sorted(versions(ctx).items(), key=lambda kv: kv[0]),
        )
    )
    with _memo_lock:
        hit = _memo.get(key)
        if hit and time.monotonic() - hit[0] < MEMO_TTL:
            return hit[1]
        flight = _inflight.setdefault(key, threading.Lock())
    # single flight: a second request for the same dashboard waits for the one computing it (a widget whose budget ran
    # out still completes its computation for the next reader) instead of running the engines twice in parallel
    with flight:
        with _memo_lock:
            hit = _memo.get(key)
            if hit and time.monotonic() - hit[0] < MEMO_TTL:
                return hit[1]
        out = tiles.tiles(ctx.tenant, ctx.user_id, {"id": dash}, values)
        now = time.monotonic()
        with _memo_lock:
            _memo[key] = (now, out)
            for k in [k for k, (at, _) in _memo.items() if now - at > MEMO_TTL]:
                _memo.pop(k, None)
            _inflight.pop(key, None)
    return out


def clear_memo() -> None:
    with _memo_lock:
        _memo.clear()


def _forecast_class(tenant_id: str) -> tuple[str, dict[str, Any] | None]:
    """The working forecast's class: an approved or published forecast version is the released outlook
    (OFFICIAL_FORECAST); a draft is DRAFT (Step 01 §5.4: a draft forecast is not an outlook)."""
    pid = model.working_plan_id(tenant_id)
    if not pid:
        return "DRAFT", None
    plan = fstore.q(
        "SELECT id, name, status, version FROM fpa_plan WHERE tenant_id=%s AND id=%s",
        (tenant_id, pid),
        one=True,
    )
    status = (plan or {}).get("status")
    return (
        "OFFICIAL_FORECAST" if status in ("approved", "published") else "DRAFT"
    ), plan


def _tile(
    ctx: Ctx, dash: str, tile_id: str
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, Output | None]:
    s, no = _reader(ctx, dash)
    if no:
        return None, None, no
    try:
        out = legacy_dashboard(ctx, dash)
    except HTTPException as exc:
        d = exc.detail
        return (
            None,
            None,
            not_ready(d.get("message") if isinstance(d, dict) else str(d)),
        )
    except data.NeedsSetup as exc:
        return None, None, not_ready(str(exc))
    tile = next((t for t in out["tiles"] if t["id"] == tile_id), None)
    if tile is None:
        # e.g. the group statements for a reader without group scope: the legacy dashboard leaves the tile out
        return (
            None,
            out,
            not_ready("This view needs group-level FP&A scope (the group statements)."),
        )
    return tile, out, None


def _empty(tile: dict[str, Any]) -> Output:
    """The legacy "nothing to draw" as a typed status: a missing dependency is NOT_READY (with the legacy reason); an
    empty list in the reader's scope (e.g. no open variance case) is EMPTY — never a zero."""
    msg = tile.get("empty")
    if not msg:
        return Output(
            data_status="EMPTY", reason="Nothing to show in your scope for this period."
        )
    return Output(
        data_status="EMPTY" if "in your scope" in msg else "NOT_READY", reason=msg
    )


def _base(
    ctx: Ctx,
    out: Output,
    dash: str,
    tile_id: str,
    legacy: dict[str, Any] | None,
    tile: dict[str, Any] | None,
) -> Output:
    tid = ctx.tenant.tenant_id
    try:
        out.actuals_cutoff = data.cutoff(tid)
    except data.NeedsSetup:
        out.actuals_cutoff = None
    out.as_of = ((legacy or {}).get("windows") or {}).get("asof") or out.as_of
    out.currency = tiles.currency(tid)["code"] if out.actuals_cutoff else None
    v = versions(ctx)
    out.data_product_versions = {
        "finance.actuals": {"cutoff": v.get("cutoff"), "binding": v.get("binding")},
        "finance.plan": {"plans": v.get("plans")},
    }
    out.metric_versions = v.get("metrics") if isinstance(v.get("metrics"), dict) else {}
    out.engine_version = ENGINE
    out.provenance_tier = PROVENANCE
    out.evidence_refs.append(
        {
            "kind": "legacy_tile",
            "ref": f"budgeting_fpa:{dash}#{tile_id}",
            "note": "computed by fpa/tiles.py (the legacy dashboard's own reader)",
        }
    )
    for sl in (tile or {}).get("source_labels") or []:
        out.evidence_refs.append(
            {"kind": "source", "ref": sl["table"], "label": sl["label"]}
        )
    s = sc.of(tid, ctx.user_id)
    out.resolved_scope = _scope_public(s, ctx)
    out.limitations.append(
        "Provenance tier warehouse-seeded: the figures are read from the warehouse fixture "
        "through the FP&A binding; no ETL run certifies them yet (Step 01)."
    )
    return out


def _render(tile: dict[str, Any], **extra: Any) -> dict[str, Any]:
    r = {
        ("tile_type" if k == "type" else k): tile[k]
        for k in RENDER_KEYS
        if k in tile and tile[k] is not None
    }
    r.update(extra)
    return r


def _status(out: Output) -> Output:
    drafty = any(s.get("value_class") in ("DRAFT", "SIMULATION") for s in out.series)
    out.data_status = "QUALIFIED" if (drafty or out.findings) else "READY"
    if drafty:
        out.limitations.append(
            "Draft or simulated series are labelled as such: they are not an approved budget or an "
            "official forecast."
        )
    return out


# ----------------------------------------------------------------------------------------------- FIN-01


def _cockpit(ctx: Ctx, fn: str) -> Output | None:
    """An organisation with only the cockpit part: the same access checks, then the cockpit's figures
    (providers/fpa_cockpit.py); None for an organisation with the ledger part."""
    if not fpa_cockpit.only(ctx.tenant.tenant_id):
        return None
    _, no = _reader(ctx, "fpa-overview")
    return no or getattr(fpa_cockpit, fn)(ctx)


def run_kpi(ctx: Ctx) -> Output:
    if (c := _cockpit(ctx, "run_kpi")) is not None:
        return c
    kpi = ctx.config["kpi"]
    dash = kpi_source(kpi)
    if dash is None:
        return not_ready(f"No finance view computes {kpi}.")
    tile, legacy, no = _tile(ctx, dash, "kpis")
    if no:
        return no
    row = next((r for r in tile["rows"] if r.get("metric_id") == kpi), None)
    if (
        row is None
        and KPI_CLASS.get(kpi) == FORECAST
        and not sc.of(ctx.tenant.tenant_id, ctx.user_id).all
    ):
        return not_ready(
            "This forecast figure comes from the group statements: it needs group-level FP&A scope."
        )
    if row is None:
        why = (
            tile.get("empty")
            or "Its source has no data in your scope yet (e.g. no working forecast or approved "
            "budget)."
        )
        return not_ready(f"This figure is not available: {why}")
    vc = KPI_CLASS.get(kpi, "CALCULATED")
    plan = None
    if vc == FORECAST:
        vc, plan = _forecast_class(ctx.tenant.tenant_id)
    series = [{"name": "value", "value_class": vc}]
    if row.get("prev") is not None:
        series.append(
            {
                "name": "prev",
                "value_class": "APPROVED_BUDGET"
                if "budget" in str(row.get("vs") or "")
                else "ACTUAL",
            }
        )
    glossary = next(
        (g for g in legacy.get("glossary") or [] if g["metric_id"] == kpi), None
    )
    out = Output(
        data_status="READY",
        rows=[{**row, "value_class": vc}],
        render={"tile_type": "kpis"},
        title=str(row.get("label") or ctx.definition.get("display_name")),
        value_class=vc,
        series=series,
    )
    out = _base(ctx, out, dash, f"kpis/{kpi}", legacy, tile)
    if glossary:
        out.evidence_refs.insert(
            0,
            {
                "kind": "definition",
                "ref": f"glossary:{kpi}",
                "label": glossary["metric_name"],
                "text": glossary.get("notes"),
            },
        )
    if plan:
        out.plan_artifact_ref = f"fpa_plan:{plan['id']}@v{plan.get('version')}"
    _reconcile(ctx, out, kpi, row)
    return _status(out)


def _reconcile(ctx: Ctx, out: Output, kpi: str, row: dict[str, Any]) -> None:
    """S02-R-07: a KPI that is also a registered metric is recomputed through the metric registry for the same window
    and compared to the cent; a difference is a recorded finding, never hidden."""
    mid = KPI_METRIC.get(kpi)
    if not mid:
        return
    s = sc.of(ctx.tenant.tenant_id, ctx.user_id)
    if (
        not s.all
        or ctx.config.get("entity", "all") != "all"
        or ctx.config.get("unit", "all") != "all"
    ):
        out.limitations.append(
            f"The metric-registry reconciliation of {mid} runs at group scope only: not run for "
            "a narrowed scope."
        )
        return
    from . import metric  # noqa: PLC0415

    cut = out.actuals_cutoff
    if not cut:
        return
    w = tiles.window(ctx.config.get("period", "ytd"), cut)
    try:
        got = metric.value(
            ctx.tenant, mid, w["dates"]["cur_start"], w["dates"]["cur_end"]
        )
    except Exception as exc:  # noqa: BLE001 — recorded, the KPI itself stands
        out.findings.append(
            {
                "code": "METRIC_RECONCILIATION_ERROR",
                "metric_id": mid,
                "detail": str(exc)[:200],
            }
        )
        out.control_state = "WARN"
        return
    diff = round(float(row["value"]) - float(got["value"] or 0.0), 2)
    ok = abs(diff) <= 0.01
    out.evidence_refs.append(
        {
            "kind": "metric",
            "ref": f"metric:{mid}@v{got['version']}",
            "label": f"Registry {mid} v{got['version']}",
            "registry_value": got["value"],
            "difference": diff,
        }
    )
    out.metric_versions[mid] = got["version"]
    out.control_state = "PASS" if ok else "WARN"
    if not ok:
        out.findings.append(
            {
                "code": "METRIC_DISCREPANCY",
                "metric_id": mid,
                "registry_value": got["value"],
                "widget_value": row["value"],
                "difference": diff,
                "detail": "the finance view and the registered metric differ: a discrepancy record for "
                "the Finance owner (§13.2), the widget shows the finance view's figure",
            }
        )


# ----------------------------------------------------------------------------------------------- FIN-02…04, PLAN-03


def _series_view(ctx: Ctx, view: str) -> Output:
    dash, tile_id = VIEW_SOURCE[view]
    tile, legacy, no = _tile(ctx, dash, tile_id)
    if no:
        return no
    if not tile["rows"]:
        return _base(ctx, _empty(tile), dash, tile_id, legacy, tile)
    fc, plan = _forecast_class(ctx.tenant.tenant_id)
    classes: dict[str, str | None] = {}
    rows = []
    for r in tile["rows"]:
        name = r.get("series")
        vc = SERIES_CLASS.get(str(name), "CALCULATED") if name is not None else None
        vc = fc if vc == FORECAST else vc
        classes.setdefault(str(name), vc)
        rows.append({**r, "value_class": vc})
    out = Output(
        data_status="READY",
        rows=rows,
        render=_render(tile),
        title=tile.get("title") or "",
        subtitle=tile.get("subtitle"),
        series=[{"name": k, "value_class": v} for k, v in classes.items()],
    )
    if any(v == fc for v in classes.values()) and plan:
        out.plan_artifact_ref = f"fpa_plan:{plan['id']}@v{plan.get('version')}"
    out = _base(ctx, out, dash, tile_id, legacy, tile)
    return _status(out)


def run_trend(ctx: Ctx) -> Output:
    view = ctx.config["view"]
    if view == "official_forecast":
        from . import forecast  # noqa: PLC0415

        return forecast.run(ctx)
    if (c := _cockpit(ctx, "run_trend")) is not None:
        return c
    return _series_view(ctx, view)


def _ranked(ctx: Ctx, view: str, value_class: str, prev_class: str | None) -> Output:
    dash, tile_id = VIEW_SOURCE[view]
    tile, legacy, no = _tile(ctx, dash, tile_id)
    if no:
        return no
    if not tile["rows"]:
        return _base(ctx, _empty(tile), dash, tile_id, legacy, tile)
    rows = [{**r, "value_class": value_class} for r in tile["rows"]]
    series = [{"name": "value", "value_class": value_class}]
    if prev_class and any(r.get("prev") is not None for r in rows):
        series.append({"name": "prev", "value_class": prev_class})
    out = Output(
        data_status="READY",
        rows=rows,
        render=_render(tile),
        title=tile.get("title") or "",
        subtitle=tile.get("subtitle"),
        value_class=value_class,
        series=series,
    )
    return _status(_base(ctx, out, dash, tile_id, legacy, tile))


def run_variance(ctx: Ctx) -> Output:
    if (c := _cockpit(ctx, "run_variance")) is not None:
        return c
    view = ctx.config["view"]
    dash, tile_id = VIEW_SOURCE[view]
    if view == "open_cases":
        return _ranked(ctx, view, "CALCULATED", None)
    tile, legacy, no = _tile(ctx, dash, tile_id)
    if no:
        return no
    if not tile["rows"]:
        return _base(ctx, _empty(tile), dash, tile_id, legacy, tile)
    kind_class = {"start": "APPROVED_BUDGET", "delta": "CALCULATED", "end": "ACTUAL"}
    rows = [
        {**r, "value_class": kind_class.get(str(r.get("kind")), "CALCULATED")}
        for r in tile["rows"]
    ]
    out = Output(
        data_status="READY",
        rows=rows,
        render=_render(tile),
        title=tile.get("title") or "",
        subtitle=tile.get("subtitle"),
        series=[
            {"name": "Budget EBITDA", "value_class": "APPROVED_BUDGET"},
            {"name": "Line effects (actual − budget)", "value_class": "CALCULATED"},
            {"name": "Actual EBITDA", "value_class": "ACTUAL"},
        ],
    )
    # §9.3: the components tie to the displayed total, or the residual is shown
    start = sum(float(r["value"]) for r in rows if r.get("kind") == "start")
    deltas = sum(float(r["value"]) for r in rows if r.get("kind") == "delta")
    end = sum(float(r["value"]) for r in rows if r.get("kind") == "end")
    residual = round(start + deltas - end, 2)
    out.control_state = "PASS" if abs(residual) <= 0.01 else "WARN"
    if abs(residual) > 0.01:
        out.findings.append(
            {
                "code": "BRIDGE_RESIDUAL",
                "residual": residual,
                "detail": "budget + line effects does not tie to actual EBITDA",
            }
        )
    return _status(_base(ctx, out, dash, tile_id, legacy, tile))


def run_contribution(ctx: Ctx) -> Output:
    if (c := _cockpit(ctx, "run_contribution")) is not None:
        return c
    view = ctx.config["view"]
    if view == "ebitda_by_unit":
        return _ranked(ctx, view, "ACTUAL", "APPROVED_BUDGET")
    return _ranked(ctx, view, "CALCULATED", None)


def run_scenarios(ctx: Ctx) -> Output:
    fc, _ = _forecast_class(ctx.tenant.tenant_id)
    return _ranked(ctx, "scenario_ebitda", "SIMULATION", fc)
