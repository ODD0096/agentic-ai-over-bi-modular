"""The Financial Baseline as governed widget providers (Step 05 §10; slice P0-F): BASE-01 Financial Baseline,
BASE-02 Baseline Controls, BASE-03 Baseline Diagnostics.

Each reads the organisation's most relevant **stored package** (the newest accepted one, else the newest candidate,
``baseline/service.latest_for_tenant``) and computes nothing: every value is a field of the package the inspector,
the Project Space and the Task Cockpit read (BL-069: same result hash everywhere). Access is re-checked on every call:
module, ``fpa:read`` and an FP&A scope that covers every entity of the package — otherwise ACCESS_DENIED with no
figure (a scoped reader never gets a group total). A package whose sources changed reads STALE with its reason.
"""

from __future__ import annotations

from typing import Any

from auto_ontology.server.fpa import data
from auto_ontology.server.fpa import scope as sc

from . import Ctx, Output, denied, not_ready

ENGINE = "baseline-facade-v1"
VC = {
    "ACTUAL_CLOSED": "ACTUAL",
    "PRIOR_YEAR_ACTUAL": "ACTUAL",
    "BUDGET_APPROVED": "APPROVED_BUDGET",
    "DATA_MISSING": "CALCULATED",
}


def _bl() -> Any:
    from auto_ontology.server.baseline import flags, service  # noqa: PLC0415

    return flags, service


def versions(ctx: Ctx) -> dict[str, Any]:
    try:
        _f, service = _bl()
        r = service.latest_for_tenant(ctx.tenant.tenant_id)
        if not r:
            return {"package": None}
        return {
            "package": r["id"],
            "content_hash": r["content_hash"],
            "status": service.lifecycle(ctx.tenant.tenant_id, r),
        }
    except Exception as exc:  # noqa: BLE001 — an unreadable version is part of the key, never a guess
        return {"unavailable": type(exc).__name__}


def _read(
    ctx: Ctx,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, Output | None]:
    flags, service = _bl()
    if not flags.enabled():
        return (
            None,
            None,
            not_ready(
                "Financial baseline processing is switched off (FF_BASELINE_V1=0)."
            ),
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
            denied(
                "The financial baseline needs the FP&A read permission with a data scope."
            ),
        )
    r = service.latest_for_tenant(t.tenant_id)
    if not r:
        return (
            None,
            None,
            not_ready(
                "No financial baseline has been prepared yet: prepare one from the annual "
                "budget project."
            ),
        )
    try:
        vis = (
            set(data.hierarchy(t.tenant_id)["entities"])
            if s.all
            else set(s.allowed_entities(data.hierarchy(t.tenant_id)))
        )
    except data.NeedsSetup as exc:
        return None, None, not_ready(str(exc))
    if not set(r["scope"]["entity_ids"]) <= vis:
        return (
            None,
            None,
            denied("The latest baseline covers entities outside your FP&A scope."),
        )
    view = service._public(t.tenant_id, r, full=False)  # noqa: SLF001
    return r, view, None


def _common(out: Output, r: dict[str, Any], view: dict[str, Any]) -> Output:
    out.currency = r["currency"]
    out.as_of = str(r["created_at"])
    out.actuals_cutoff = r["cutoff"]
    out.engine_version = ENGINE
    out.provenance_tier = r["provenance"].get("tier")
    out.data_product_versions = {
        "finance.baseline": {
            "id": r["id"],
            "content_hash": r["content_hash"],
            "source_hash": r["source_hash"],
            "status": view["status"],
        }
    }
    out.metric_versions = {
        k: v["version"]
        for k, v in (r["metric_versions"] or {}).items()
        if isinstance(v, dict) and v.get("version")
    }
    out.evidence_refs.append(
        {
            "kind": "definition",
            "ref": f"baseline:{r['id']}",
            "label": f"Financial baseline · {view['status_label']}",
            "text": f"Actuals to {view['cutoff_label']} · "
            f"{r['allowed_use_class'].replace('_', ' ').lower().replace('ytd', 'YTD')} · "
            f"{r['provenance'].get('label')}",
        }
    )
    out.limitations += list(r["limitations"] or [])
    if view["status"] not in ("ACCEPTED_FOR_TARGETS",):
        out.limitations.insert(
            0,
            "Draft baseline · not accepted"
            if view["status"] != "CERTIFIED"
            else "Actuals certified · not yet accepted for targets",
        )
    out.control_state = "FAIL" if r["status"] == "BLOCKED_HARD" else "PASS"
    out.resolved_scope = {
        "entities": r["scope"]["entity_ids"],
        "scope_kind": r["scope_kind"],
    }
    if view["staleness"]["stale"]:
        out.data_status = "STALE"
        out.findings.append(
            {
                "code": "STALE_BASELINE",
                "detail": f"Baseline requires refresh: {view['staleness']['reason']}",
            }
        )
    return out


def run_kpis(ctx: Ctx) -> Output:
    r, view, no = _read(ctx)
    if no:
        return no
    cmp_ = ctx.config.get("comparison", "budget")
    res = r["results"]
    k = {x["kpi"]: x for x in res["kpis"]}
    rows = []
    for key in ("revenue", "ebitda", "operating_costs", "net_profit"):
        x = k[key]
        ref = x["budget_ytd"] if cmp_ == "budget" else x["prior_ytd"]
        rows.append(
            {
                "label": x["label"],
                "value": x["value"],
                "prev": ref,
                "format": "money",
                "metric_id": x.get("metric_ref"),
                "better": "down" if x["direction"] == "lower_is_better" else "up",
                "vs": "approved budget"
                if cmp_ == "budget"
                else "same months last year",
                "value_class": VC.get(x["value_class"], "CALCULATED"),
                "sub": x["window_label"],
            }
        )
    cash = next(p for p in res["positions"] if p["kpi"] == "cash")
    rows.append(
        {
            "label": cash["label"],
            "value": cash["value"],
            "prev": cash.get("prior"),
            "format": "money",
            "metric_id": "cash",
            "better": "up",
            "vs": "a year earlier",
            "value_class": "ACTUAL",
            "sub": cash["window_label"],
        }
    )
    out = Output(
        data_status="QUALIFIED" if r["allowed_use_class"] == "YTD_ONLY" else "READY",
        rows=rows,
        render={"tile_type": "kpis"},
        title="Financial baseline",
        subtitle=f"Actual · closed to {view['cutoff_label']} · {view['status_label']}",
        value_class="ACTUAL",
        series=[
            {"name": "value", "value_class": "ACTUAL"},
            {
                "name": "prev",
                "value_class": "APPROVED_BUDGET" if cmp_ == "budget" else "ACTUAL",
            },
        ],
    )
    if r["outlook"].get("status") != "RELEASED":
        out.limitations.append("No approved year-end outlook: no full-year figure.")
    return _common(out, r, view)


def run_controls(ctx: Ctx) -> Output:
    r, view, no = _read(ctx)
    if no:
        return no
    word = {
        "PASS": "Passed",
        "FAILED": "Failed",
        "WARN": "Warning",
        "NOT_AVAILABLE": "Not available",
        "NOT_APPLICABLE": "Not applicable",
    }
    rows = [
        {
            "control": c["title"],
            "severity": c["severity"].capitalize(),
            "outcome": word.get(c["outcome"], c["outcome"]),
            "detail": c["detail"],
            "value_class": "CALCULATED",
        }
        for c in r["controls"]
    ]
    s = view["control_summary"]
    out = Output(
        data_status="READY",
        rows=rows,
        title="Baseline controls",
        subtitle=f"{s['hard_passed']} of {s['hard_total']} hard controls pass · {view['status_label']}",
        render={
            "tile_type": "table",
            "columns": [
                {"key": "control", "label": "Control"},
                {"key": "severity", "label": "Severity"},
                {"key": "outcome", "label": "Outcome"},
                {"key": "detail", "label": "Detail"},
            ],
        },
        value_class="CALCULATED",
        series=[{"name": "controls", "value_class": "CALCULATED"}],
    )
    return _common(out, r, view)


def run_diagnostics(ctx: Ctx) -> Output:
    r, view, no = _read(ctx)
    if no:
        return no
    cls = {
        "VERIFIED_CALCULATION": "Verified calculation",
        "VERIFIED_SOURCE_FACT": "Source fact",
        "HYPOTHESIS": "AI hypothesis · needs verification",
    }
    rows = [
        {
            "finding": f["title"],
            "classification": cls.get(f["classification"], f["classification"]),
            "statement": f["statement"],
            "owner": f["suggested_owner_role"],
            "value_class": "CALCULATED",
        }
        for f in (r["diagnostics"].get("findings") or [])[:12]
    ]
    out = Output(
        data_status="READY" if rows else "EMPTY",
        rows=rows,
        title="Baseline diagnostics",
        subtitle="Computed findings first; driver links are labelled hypotheses",
        render={
            "tile_type": "table",
            "columns": [
                {"key": "finding", "label": "Finding"},
                {"key": "classification", "label": "Basis"},
                {"key": "statement", "label": "What the figures say"},
                {"key": "owner", "label": "Owner"},
            ],
        },
        value_class="CALCULATED",
        series=[{"name": "findings", "value_class": "CALCULATED"}],
    )
    out.findings += [
        {"code": f["finding_type"], "detail": f["statement"]}
        for f in (r["diagnostics"].get("findings") or [])[:3]
    ]
    return _common(out, r, view)
