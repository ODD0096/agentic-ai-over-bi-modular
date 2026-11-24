"""Target Processing as governed widget providers (Step 06 §11.2): PLAN-01 Target Comparison and PLAN-04 Target
Allocation.

Each reads the organisation's most relevant **stored** target package (the newest approved at G1, else the newest
package, ``targets/service.latest_package``) — the G1-approved revision when there is one, else the latest revision —
and computes nothing: every value is a field of that revision or of the comparisons the target service derives from the
pinned baseline (the same figures as the Target Studio and the Task Cockpit, TP-071). Access is re-checked on every
call: module, ``fpa:read`` and an FP&A scope covering every entity of the package — otherwise ACCESS_DENIED with no
figure (a business-unit reader never infers the group target, TP-047/073). A proposed target is DRAFT; only a revision
approved at G1 is APPROVED_TARGET — never an approved budget.
"""

from __future__ import annotations

from typing import Any

from auto_ontology.server.fpa import data
from auto_ontology.server.fpa import scope as sc

from . import Ctx, Output, denied, not_ready

ENGINE = "targets-facade-v1"
KPI = {"revenue": "REV_FY", "ebitda": "EBITDA_FY", "capex": "CAPEX_FY"}
BASIS = {"budget": "PRIOR_APPROVED_BUDGET", "prior_year": "PRIOR_FY_ACTUAL"}


def _svc() -> Any:
    from auto_ontology.server.targets import flags, service  # noqa: PLC0415

    return flags, service


def versions(ctx: Ctx) -> dict[str, Any]:
    try:
        _f, service = _svc()
        pkg = service.latest_package(ctx.tenant.tenant_id)
        if not pkg:
            return {"package": None}
        rev = service._approved(ctx.tenant.tenant_id, pkg) or service._latest(  # noqa: SLF001
            ctx.tenant.tenant_id, pkg["id"]
        )
        return {
            "package": pkg["id"],
            "revision": rev["revision_no"],
            "content_hash": rev["content_hash"],
        }
    except Exception as exc:  # noqa: BLE001 — an unreadable version is part of the key, never a guess
        return {"unavailable": type(exc).__name__}


def _read(ctx: Ctx) -> tuple[dict[str, Any] | None, Output | None]:
    flags, service = _svc()
    if not flags.enabled():
        return None, not_ready("Target setting is switched off (FF_TARGETS_V1=0).")
    t = ctx.tenant
    if not t.has_module("budgeting_fpa"):
        return None, denied(
            "Budgeting & FP&A is not switched on for your organisation."
        )
    s = sc.of(t.tenant_id, ctx.user_id)
    if "fpa:read" not in s.perms or s.empty:
        return None, denied("Targets need the FP&A read permission with a data scope.")
    pkg = service.latest_package(t.tenant_id)
    if not pkg:
        return None, not_ready(
            "No target package yet: it is opened in the annual budget's target-setting project once the "
            "financial baseline is accepted."
        )
    approved = service._approved(t.tenant_id, pkg)  # noqa: SLF001
    rev = approved or service._latest(t.tenant_id, pkg["id"])  # noqa: SLF001
    try:
        h = data.hierarchy(t.tenant_id)
    except data.NeedsSetup as exc:
        return None, not_ready(str(exc))
    vis = set(h["entities"]) if s.all else set(s.allowed_entities(h))
    if not set(rev["content"]["scope"]["entity_ids"]) <= vis:
        return None, denied(
            "The target package covers entities outside your FP&A scope."
        )
    view = service._public(t.tenant_id, pkg, rev)  # noqa: SLF001
    return view, None


def _vc(view: dict[str, Any]) -> str:
    return (
        "APPROVED_TARGET"
        if view["status"] == "APPROVED_FOR_BUDGET_SUBMISSIONS"
        else "DRAFT"
    )


def _f(v: Any) -> float | None:
    return None if v is None else float(v)


def _common(out: Output, view: dict[str, Any]) -> Output:
    out.currency = view["currency"]
    out.as_of = str(view["created_at"])
    out.actuals_cutoff = view["calendar"]["actuals_cutoff"]
    out.engine_version = ENGINE
    out.provenance_tier = view["baseline"].get("provenance_tier")
    out.data_product_versions = {
        "finance.targets": {
            "package": view["package_id"],
            "revision": view["revision"],
            "content_hash": view["content_hash"],
            "status": view["status"],
        },
        "finance.baseline": {
            "id": view["baseline"]["id"],
            "content_hash": view["baseline"]["hash"],
        },
    }
    out.plan_artifact_ref = f"target_package:{view['package_id']}:r{view['revision']}"
    out.evidence_refs.append(
        {
            "kind": "definition",
            "ref": f"target_package:{view['package_id']}",
            "label": f"Target package {view['package_id']} · revision {view['revision']} · {view['status_label']}",
            "text": f"Baseline {view['baseline']['id']} ({view['baseline']['use_class'].replace('_', ' ').lower()}) · "
            f"targets {view['calendar']['label']}",
        }
    )
    if view["status"] != "APPROVED_FOR_BUDGET_SUBMISSIONS":
        out.limitations.insert(0, "Proposed targets · not approved at G1")
    out.limitations += list(view.get("conditions") or [])
    fin = (view.get("calculation") or {}).get("financial") or {}
    if fin.get("status") and fin["status"] != "FINANCIALLY_VERIFIED":
        out.limitations.append(fin.get("reason") or "Not financially validated.")
    summ = (view.get("calculation") or {}).get("summary") or {}
    out.control_state = (
        "FAIL"
        if summ.get("hard_failures")
        else ("PASS" if view.get("calculation") else "NOT_RUN")
    )
    out.resolved_scope = {
        "entities": view["scope"]["entity_ids"],
        "scope_kind": view["scope"]["scope_kind"],
    }
    if view["status"] == "STALE":
        out.data_status = "STALE"
        out.findings.append(
            {
                "code": "STALE_TARGETS",
                "detail": "The baseline changed: the targets need a rebase.",
            }
        )
    return out


def run_comparison(ctx: Ctx) -> Output:
    view, no = _read(ctx)
    if no:
        return no
    assert view is not None
    basis = BASIS.get(
        str(ctx.config.get("comparison") or "budget"), "PRIOR_APPROVED_BUDGET"
    )
    vc = _vc(view)
    cmp_ = {c["metric_id"]: c for c in view.get("comparisons") or []}
    rows = []
    for t in view["targets"]:
        if not t["headline"]:
            continue
        crow = {
            r["basis"]: r for r in (cmp_.get(t["metric_id"]) or {}).get("rows") or []
        }
        ref = crow.get("POSITION_AT_CUTOFF") or crow.get(basis) or {}
        rows.append(
            {
                "label": t["label"],
                "value": _f(t.get("value")),
                "prev": _f(ref.get("value")),
                "format": "money",
                "metric_id": t["metric_id"],
                "vs": ref.get("label") or "no comparable basis",
                "growth_pct": ref.get("growth_pct"),
                "value_class": vc,
            }
        )
    if not any(r["value"] is not None for r in rows):
        out = Output(
            data_status="EMPTY",
            reason="No target is set yet in the latest package.",
            title="Target comparison",
        )
        return _common(out, view)
    label = (
        "FY approved budget"
        if basis == "PRIOR_APPROVED_BUDGET"
        else "prior-year actual"
    )
    out = Output(
        data_status="QUALIFIED",
        rows=rows,
        render={
            "tile_type": "bars",
            "format": "money",
            "better": "up",
            "prev_label": label,
        },
        title="Target comparison",
        subtitle=f"FY{view['fiscal_year']} targets against the {label} (closing cash against the latest closed "
        f"month) · {view['status_label']}",
        value_class=vc,
        series=[
            {"name": "value", "value_class": vc},
            {
                "name": "prev",
                "value_class": "APPROVED_BUDGET"
                if basis == "PRIOR_APPROVED_BUDGET"
                else "ACTUAL",
            },
        ],
    )
    out.limitations.append(
        "FY YTD is never read as annual growth; the prior year without a released outlook has no full-year figure."
    )
    return _common(out, view)


def run_allocation(ctx: Ctx) -> Output:
    view, no = _read(ctx)
    if no:
        return no
    assert view is not None
    mid = KPI.get(str(ctx.config.get("kpi") or "revenue"), "REV_FY")
    t = next((x for x in view["targets"] if x["metric_id"] == mid), None)
    a = (t or {}).get("allocation")
    if not t or not a:
        out = Output(
            data_status="EMPTY",
            reason=f"{(t or {}).get('label') or 'This target'} is not allocated to the business units yet.",
            title="Target allocation",
        )
        return _common(out, view)
    vc = _vc(view)
    rows = [
        {"label": c["name"], "value": _f(c["value"]), "value_class": vc}
        for c in a["children"]
    ]
    if a.get("group_adjustment"):
        rows.append(
            {
                "label": "Group adjustment",
                "value": _f(a["group_adjustment"]["amount"]),
                "value_class": vc,
            }
        )
    out = Output(
        data_status="QUALIFIED",
        rows=rows,
        render={"tile_type": "bars", "format": "money", "better": "up"},
        title="Target allocation",
        subtitle=f"{t['label']} · {a['method_label']} · {t['allocation_state']}",
        value_class=vc,
        series=[{"name": "value", "value_class": vc}],
    )
    for x in a.get("excluded") or []:
        out.limitations.append(f"{x['name']} excluded: {x['reason']}")
    out.limitations += list(a.get("warnings") or [])
    return _common(out, view)
