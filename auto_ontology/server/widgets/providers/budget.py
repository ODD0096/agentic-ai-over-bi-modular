"""Budget submissions as governed widget providers (Step 07 §10.1): PLAN-05 Submission Gap, PLAN-08 Budget vs Approved
Targets, PLAN-09 Monthly Budget Phasing and CTRL-04 Budget Validation.

Each reads the organisation's latest budget cycle (``budget/service.latest_cycle``) and computes nothing new: every
value is a field the budget service derives for the cycle view or a stored G3 calculation run (the same figures as the
Project Space, the Task Cockpit and the G2/G3 cards; BD-092). Access is re-checked on every call: module, ``fpa:read``
and an FP&A scope covering every entity of the cycle — a business-unit owner sees no group or other unit's figure here
(BD-091; their own unit is in their Budget Editor). A submitted or accepted budget is DRAFT; a target is
APPROVED_TARGET; nothing here is an approved or published budget. A missing submission has no value, never a zero.
"""

from __future__ import annotations

from typing import Any

from auto_ontology.server.fpa import data
from auto_ontology.server.fpa import scope as sc

from . import Ctx, Output, denied, not_ready

ENGINE = "budget-facade-v1"
METRIC = {"ebitda": "EBITDA_FY", "revenue": "REV_FY"}


def _svc() -> Any:
    from auto_ontology.server.budget import flags, service  # noqa: PLC0415

    return flags, service


def versions(ctx: Ctx) -> dict[str, Any]:
    try:
        _f, service = _svc()
        c = service.latest_cycle(ctx.tenant.tenant_id)
        if not c:
            return {"cycle": None}
        m = service.latest_manifest(ctx.tenant.tenant_id, c["id"])
        r = service.latest_run(ctx.tenant.tenant_id, c["id"], submitted_only=False)
        revs = service.store.q(
            "SELECT max(r.created_at)::text AS at, count(*) AS n FROM finance_budget_revision r JOIN finance_budget_submission s "
            "ON s.tenant_id=r.tenant_id AND s.id=r.submission_id WHERE s.tenant_id=%s AND s.cycle_id=%s",
            (ctx.tenant.tenant_id, c["id"]),
            one=True,
        )
        reviews = service.store.q(
            "SELECT count(*) AS n FROM finance_budget_review v JOIN finance_budget_revision r ON r.tenant_id=v.tenant_id AND "
            "r.id=v.revision_id JOIN finance_budget_submission s ON s.tenant_id=r.tenant_id AND s.id=r.submission_id "
            "WHERE s.tenant_id=%s AND s.cycle_id=%s",
            (ctx.tenant.tenant_id, c["id"]),
            one=True,
        )
        return {
            "cycle": c["id"],
            "revisions": revs,
            "reviews": (reviews or {}).get("n"),
            "manifest": (m or {}).get("content_hash"),
            "run": (r or {}).get("id"),
        }
    except Exception as exc:  # noqa: BLE001 — an unreadable version is part of the key, never a guess
        return {"unavailable": type(exc).__name__}


def _read(ctx: Ctx) -> tuple[dict[str, Any] | None, Output | None]:
    flags, service = _svc()
    if not flags.enabled():
        return None, not_ready(
            "Budget submissions are switched off (FF_BUDGET_SUBMISSIONS_V1=0)."
        )
    t = ctx.tenant
    if not t.has_module("budgeting_fpa"):
        return None, denied(
            "Budgeting & FP&A is not switched on for your organisation."
        )
    s = sc.of(t.tenant_id, ctx.user_id)
    if "fpa:read" not in s.perms or s.empty:
        return None, denied(
            "Budget widgets need the FP&A read permission with a data scope."
        )
    c = service.latest_cycle(t.tenant_id)
    if not c:
        return None, not_ready(
            "No budget cycle yet: it is opened in a 'Budget submissions' project once a target set is approved at G1."
        )
    try:
        h = data.hierarchy(t.tenant_id)
    except data.NeedsSetup as exc:
        return None, not_ready(str(exc))
    vis = set(h["entities"]) if s.all else set(s.allowed_entities(h))
    if not set(c["content"]["scope"]["entity_ids"]) <= vis:
        return None, denied(
            "The budget cycle covers entities outside your FP&A scope: your own unit is in your budget task."
        )
    return service.cycle_view(t.tenant_id, ctx.user_id, c["id"]), None


def _f(v: Any) -> float | None:
    return None if v is None else float(v)


def _common(out: Output, view: dict[str, Any]) -> Output:
    out.currency = view["currency"]
    out.as_of = str((view.get("run") or {}).get("created_at") or "") or None
    out.actuals_cutoff = view["calendar"].get("actuals_cutoff")
    out.engine_version = ENGINE
    out.data_product_versions = {
        "finance.budget": {
            "cycle": view["cycle_id"],
            "status": view["status"],
            "manifest": (view["manifest"]["frozen"] or {}).get("hash"),
            "run": (view.get("run") or {}).get("id"),
        },
        "finance.targets": {
            "package": view["target_ref"]["package_id"],
            "content_hash": view["target_ref"]["content_hash"],
        },
    }
    out.plan_artifact_ref = f"budget_cycle:{view['cycle_id']}"
    out.evidence_refs.append(
        {
            "kind": "definition",
            "ref": f"budget_cycle:{view['cycle_id']}",
            "label": f"Budget cycle FY{view['fiscal_year']} · {view['status_label']}",
            "text": f"On the approved target set revision {view['target_ref']['revision_no']} · budget {view['calendar']['label']}",
        }
    )
    if view["status"] != "RECONCILED_DRAFT":
        out.limitations.insert(
            0, "Budget submissions in progress · not a reconciled draft"
        )
    out.limitations.append(
        "A reconciled draft is not an approved or published budget (G4–G6 follow)."
    )
    out.resolved_scope = {
        "entities": view["scope"]["entity_ids"],
        "scope_kind": "GROUP",
    }
    return out


def run_gap(ctx: Ctx) -> Output:
    """PLAN-05: per business unit, the latest budget against its approved target; missing and waived kept apart."""
    view, no = _read(ctx)
    if no:
        return no
    assert view is not None
    mid = METRIC.get(str(ctx.config.get("kpi") or "ebitda"), "EBITDA_FY")
    rows = []
    for u in view["units"]:
        g = next((x for x in u["gaps"] if x["metric_id"] == mid), None)
        if not g:
            continue
        rows.append(
            {
                "label": u["name"],
                "value": _f(g["bottom_up"]),
                "prev": _f(g["target"]),
                "format": "money",
                "status": u["status_label"],
                "gap": _f(g["gap"]),
                "value_class": "DRAFT",
            }
        )
    lbl = "EBITDA" if mid == "EBITDA_FY" else "Revenue"
    out = Output(
        data_status="QUALIFIED",
        rows=rows,
        render={
            "tile_type": "bars",
            "format": "money",
            "better": "up",
            "prev_label": "approved target",
        },
        title="Submission gap",
        subtitle=f"{lbl} budgeted per business unit against its approved target · {view['status_label']}",
        value_class="DRAFT",
        series=[
            {"name": "value", "value_class": "DRAFT"},
            {"name": "prev", "value_class": "APPROVED_TARGET"},
        ],
    )
    missing = [r["label"] for r in rows if r["value"] is None]
    if missing:
        out.limitations.append(
            "No budget yet (no gap, not zero): " + ", ".join(missing)
        )
    for u in view["units"]:
        if u["status"] == "WAIVED_WITH_AUTHORIZED_EXCEPTION":
            out.limitations.append(
                f"{u['name']} waived by an authorised exception: outside the submitted total."
            )
    return _common(out, view)


def run_vs_target(ctx: Ctx) -> Output:
    """PLAN-08: the calculated candidate against the approved targets of the submitted units (G3 run only)."""
    view, no = _read(ctx)
    if no:
        return no
    assert view is not None
    r = view.get("run")
    if not r:
        return _common(
            Output(
                data_status="EMPTY",
                reason="No calculation yet: it runs on the submissions accepted at G2.",
                title="Budget vs approved targets",
            ),
            view,
        )
    cmp_ = r["output"]["comparison"]
    rows = []
    for mid, lbl in (("REV_FY", "Revenue"), ("EBITDA_FY", "EBITDA")):
        c = cmp_.get(mid) or {}
        rows.append(
            {
                "label": lbl,
                "value": _f(c.get("submitted_scope_bottom_up")),
                "prev": _f(c.get("submitted_scope_target")),
                "format": "money",
                "metric_id": mid,
                "value_class": "DRAFT",
            }
        )
    out = Output(
        data_status="QUALIFIED",
        rows=rows,
        render={
            "tile_type": "bars",
            "format": "money",
            "better": "up",
            "prev_label": "approved target",
        },
        title="Budget vs approved targets",
        subtitle=f"Calculation run no. {r['run_no']} on the units accepted at G2 · {view['status_label']}",
        value_class="DRAFT",
        series=[
            {"name": "value", "value_class": "DRAFT"},
            {"name": "prev", "value_class": "APPROVED_TARGET"},
        ],
    )
    tw = (cmp_.get("EBITDA_FY") or {}).get("target_without_submission")
    if tw is not None:
        out.limitations.append(
            "Targets of waived units are not compared (no submission); they stay uncovered."
        )
    out.limitations += list(r["output"].get("limitations") or [])
    out.control_state = "FAIL" if r["hard_failures"] else "PASS"
    return _common(out, view)


def run_phasing(ctx: Ctx) -> Output:
    """PLAN-09: the calculated candidate's monthly revenue or EBITDA, Jan–Dec (bridge months never in the year)."""
    view, no = _read(ctx)
    if no:
        return no
    assert view is not None
    r = view.get("run")
    if not r:
        return _common(
            Output(
                data_status="EMPTY",
                reason="No calculation yet: the monthly phasing is shown for the accepted budget.",
                title="Monthly budget phasing",
            ),
            view,
        )
    k = "ebitda" if str(ctx.config.get("kpi") or "ebitda") == "ebitda" else "revenue"
    rows = [
        {
            "label": m["label"],
            "value": _f(m[k]),
            "format": "money",
            "value_class": "DRAFT",
        }
        for m in r["output"]["monthly_pl"]
    ]
    out = Output(
        data_status="QUALIFIED",
        rows=rows,
        render={"tile_type": "bars", "format": "money", "better": "up"},
        title="Monthly budget phasing",
        subtitle=f"{'EBITDA' if k == 'ebitda' else 'Revenue'} per month, {view['calendar']['label']} · run no. {r['run_no']}",
        value_class="DRAFT",
        series=[{"name": "value", "value_class": "DRAFT"}],
    )
    out.limitations.append(
        "Bridge months "
        + ", ".join(view["calendar"].get("bridge_periods") or [])
        + " are not part of the year."
    )
    return _common(out, view)


def run_validation(ctx: Ctx) -> Output:
    """CTRL-04: the G3 run's controls (hard first) — a failing or unverifiable check is never shown as passed."""
    view, no = _read(ctx)
    if no:
        return no
    assert view is not None
    r = view.get("run")
    if not r:
        return _common(
            Output(
                data_status="EMPTY",
                reason="No calculation yet: the G3 controls run on the accepted budget.",
                title="Budget validation",
            ),
            view,
        )
    word = {"PASS": "Passed", "FAIL": "Failed", "NOT_APPLICABLE": "Not verified"}
    rows = [
        {
            "control": c["title"],
            "severity": c["severity"].capitalize(),
            "outcome": word.get(c["outcome"], c["outcome"]),
            "detail": c["detail"],
            "value_class": "CALCULATED",
        }
        for c in sorted(r["checks"], key=lambda c: (c["severity"] != "HARD", c["id"]))
    ]
    out = Output(
        data_status="READY",
        rows=rows,
        title="Budget validation",
        subtitle=f"Run no. {r['run_no']} · {'hard controls fail' if r['hard_failures'] else 'calculated with limitations'}",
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
    out.control_state = "FAIL" if r["hard_failures"] else "PASS"
    out.limitations.append(r["output"]["three_statements"]["reason"])
    return _common(out, view)
