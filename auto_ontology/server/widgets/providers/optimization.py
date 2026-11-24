"""Decision Optimization as governed widget providers (spec 02 §9; slice O6): OPT-01 Decision Trade-offs, OPT-02
Constraint Headroom, OPT-03 Intervention Mix, OPT-04 Optimization Impact, OPT-05 Optimization Evidence and AIOPT-01
AI Decision Advisor (the spec's AI-OPT-01; the registry's id pattern has one hyphen).

Each reads the organisation's **latest recorded optimization run** (``fpa_opt_run``) and its independently verified
options (``fpa_opt_candidate``); none computes a figure of its own — every value is a field of the stored, verified
result, the same one the Optimization Inspector and the Task Cockpit read (OPT-059). The option shown is the run's
primary verified option, else its first verified one, else the no-action column. A run whose sources changed reads as
STALE with its reason (never silently rebased). Access is re-checked on every call (module, ``fpa:read``,
``fpa:optimization:read``, a group-wide scope: the options rest on group cash floors and the group facility).
Every row is ``SIMULATION``: an option is never official (``is_official: false``).
"""

from __future__ import annotations

from typing import Any

from auto_ontology.server.fpa import scope as sc

from . import Ctx, Output, denied, not_ready

ENGINE = "optimization-facade-v1"


def _opt() -> Any:
    from auto_ontology.server.optimization import flags, registry, service, store  # noqa: PLC0415

    return flags, registry, service, store


def versions(ctx: Ctx) -> dict[str, Any]:
    tid = ctx.tenant.tenant_id
    try:
        _f, _r, service, store = _opt()
        r = store.q(
            "SELECT count(*) AS n, max(created_at) AS at FROM fpa_opt_run WHERE tenant_id=%s",
            (tid,),
            one=True,
        )
        d = store.q(
            "SELECT count(*) AS n FROM fpa_opt_decision WHERE tenant_id=%s",
            (tid,),
            one=True,
        )
        from auto_ontology.server.optimization import eligibility  # noqa: PLC0415

        return {
            "latest_run": service.latest_run_id(tid),
            "runs": r["n"],
            "runs_at": str(r["at"]),
            "decisions": d["n"],
            "eligibility": eligibility.version(eligibility.effective(tid)),
        }
    except Exception as exc:  # noqa: BLE001 — an unreadable version is part of the key, never a guess
        return {"unavailable": type(exc).__name__}


def _reader(ctx: Ctx) -> tuple[sc.Scope | None, Output | None]:
    flags, _r, _s, _st = _opt()
    if not flags.enabled("widgets"):
        return None, not_ready(
            "Decision optimization widgets are switched off (FF_OPTIMIZATION_WIDGETS_ENABLED=0)."
        )
    t = ctx.tenant
    if not t.has_module("budgeting_fpa"):
        return None, denied(
            "Budgeting & FP&A is not switched on for your organisation."
        )
    s = sc.of(t.tenant_id, ctx.user_id)
    if "fpa:read" not in s.perms or "fpa:optimization:read" not in s.perms or s.empty:
        return None, denied(
            "Optimization results need the FP&A read and optimization read permissions with a data scope."
        )
    if not s.all:
        return None, denied(
            "Optimization options rest on group cash floors and the group facility: they need a group-wide FP&A "
            "scope."
        )
    return s, None


def _run(ctx: Ctx) -> tuple[dict[str, Any] | None, Output | None]:
    _f, _r, service, _st = _opt()
    rid = service.latest_run_id(ctx.tenant.tenant_id)
    if not rid:
        return None, not_ready(
            "No optimization run yet: open Optimize from the Scenario Comparison or Driver Library widget."
        )
    return service.get_run(ctx.tenant.tenant_id, ctx.user_id, rid), None


def _selected(run: dict[str, Any]) -> dict[str, Any]:
    ver = [c for c in run["candidates"] if c["status"] == "VERIFIED"]
    prim = [c for c in ver if c["primary"]]
    return (prim or ver or run["candidates"])[0]


def _common(ctx: Ctx, out: Output, run: dict[str, Any], s: sc.Scope) -> Output:
    out.currency = run.get("currency")
    out.as_of = str(run["created_at"])
    out.engine_version = ENGINE
    out.value_class = out.value_class or "SIMULATION"
    out.data_product_versions = {
        "optimization.run": {
            "id": run["run_id"],
            "input_hash": run["input_hash"],
            "result_hash": run["result_hash"],
            "baseline": run["baseline_id"],
        }
    }
    out.evidence_refs += [
        {
            "kind": "definition",
            "ref": f"optimization_run:{run['run_id']}",
            "label": f"Run {run['run_id']} · {run['title']}",
            "text": f"{run['outcome']} · {run['business_eligibility']} · solver {run['solver_status']} · "
            f"verification {run['verification_status']}",
        },
        {
            "kind": "source",
            "ref": f"baseline:{run['baseline_id']}",
            "label": f"Baseline {run['baseline_id']}",
        },
    ]
    out.limitations += [
        "Simulation · not an approved target, budget or forecast.",
        run["disclosure"]["optimality"],
        run["disclosure"]["operational"],
    ]
    if "PROVISIONAL_BRIDGE" in (run["result"].get("qualifications") or []):
        out.limitations.append(
            "Conditional — provisional bridge (working estimate, not a released outlook)."
        )
    out.resolved_scope = s.public()
    out.control_state = "PASS" if run["verification_status"] == "PASS" else "FAIL"
    if run["freshness"]["stale"]:
        out.data_status = "STALE"
        out.findings.append(
            {
                "code": "STALE_SOURCE_VERSION",
                "detail": f"Blocked — source changed: {run['freshness']['reason']}",
            }
        )
    return out


def _window(run: dict[str, Any]) -> str:
    return run["result"]["horizon"]["window_label"]


def _last(run: dict[str, Any]) -> str:
    from auto_ontology.server.simulation import baseline  # noqa: PLC0415

    return baseline.month_label(run["result"]["horizon"]["objective_month"])


# ----------------------------------------------------------------------------------------------- OPT-01


def run_tradeoffs(ctx: Ctx) -> Output:
    s, no = _reader(ctx)
    if no:
        return no
    run, no = _run(ctx)
    if no:
        return no
    _f, registry, _s, _st = _opt()
    rows = []
    for c in run["candidates"]:
        if c["status"] == "DUPLICATE":
            continue
        o = c["verified"]["objectives"]
        rows.append(
            {
                "option": "No action"
                if c["candidate_key"] == "NO_ACTION"
                else (registry.OBJECTIVES.get(c["objective"]) or {}).get("label"),
                "status": c["label"] + (" · dominated" if c["dominated_by"] else ""),
                "net_cash_end": o["max_net_cash_end"]["candidate"],
                "ebitda_change": o["min_ebitda_disruption"]["candidate"],
                "intervention": o["min_intervention_amount"]["candidate"],
                "candidate_id": c["candidate_id"],
                "value_class": "SIMULATION",
            }
        )
    out = Output(
        data_status="QUALIFIED",
        rows=rows,
        render={
            "tile_type": "table",
            "columns": [
                {"key": "option", "label": "Option"},
                {"key": "status", "label": "Status"},
                {
                    "key": "net_cash_end",
                    "label": f"Net cash at {_last(run)}",
                    "format": "money",
                },
                {"key": "ebitda_change", "label": "EBITDA change", "format": "money"},
                {"key": "intervention", "label": "Levers moved", "format": "money"},
            ],
        },
        title="Decision trade-offs",
        subtitle=f"No action and the verified options of run {run['run_id']} · {_window(run)}",
        value_class="SIMULATION",
        series=[{"name": "options", "value_class": "SIMULATION"}],
    )
    return _common(ctx, out, run, s)


# ----------------------------------------------------------------------------------------------- OPT-02


def run_headroom(ctx: Ctx) -> Output:
    s, no = _reader(ctx)
    if no:
        return no
    run, no = _run(ctx)
    if no:
        return no
    c = _selected(run)
    rows = [
        {
            "label": e["entity"],
            "value": e["candidate"]["headroom"],
            "prev": e["baseline"]["headroom"],
            "value_class": "SIMULATION",
        }
        for e in c["verified"]["headroom"]["entities"]
    ]
    f = c["verified"]["headroom"]["facility"]
    out = Output(
        data_status="QUALIFIED",
        rows=rows,
        render={
            "tile_type": "bars",
            "format": "money",
            "better": "up",
            "prev_label": "no action",
        },
        title="Constraint headroom",
        subtitle=f"Lowest month-end cash above each entity's floor · {c['label']} (tick: no action) · "
        f"facility peak within the cap",
        value_class="SIMULATION",
        series=[
            {"name": "value", "value_class": "SIMULATION"},
            {"name": "prev", "value_class": "SIMULATION"},
        ],
    )
    out.limitations.append(
        f"Checked over every modelled month ({run['result']['horizon']['calculated'][0]} to "
        f"{run['result']['horizon']['calculated'][-1]}); facility cap {f['cap']:,.0f}, peak drawn "
        f"{f['candidate_peak']:,.0f}."
    )
    return _common(ctx, out, run, s)


# ----------------------------------------------------------------------------------------------- OPT-03


def run_mix(ctx: Ctx) -> Output:
    s, no = _reader(ctx)
    if no:
        return no
    run, no = _run(ctx)
    if no:
        return no
    c = _selected(run)
    agg: dict[tuple[str, str], float] = {}
    for x in c["verified"]["levers"]:
        k = (x["entity"], x["label"])
        agg[k] = agg.get(k, 0.0) + x["amount"]
    rows = [
        {"label": f"{e} · {lab.lower()}", "value": v, "value_class": "SIMULATION"}
        for (e, lab), v in sorted(agg.items(), key=lambda kv: -kv[1])
    ]
    out = Output(
        data_status="QUALIFIED" if rows else "EMPTY",
        rows=rows,
        render={
            "tile_type": "bars",
            "format": "money",
            "better": "none",
            "sort": "none",
        },
        title="Intervention mix",
        subtitle=f"{c['label']} · per entity and lever over {_window(run)}; deferrals move timing, "
        "reductions lower spend (not added together)",
        value_class="SIMULATION",
        series=[{"name": "value", "value_class": "SIMULATION"}],
        reason=None if rows else "The option moves no lever (no intervention).",
    )
    return _common(ctx, out, run, s)


# ----------------------------------------------------------------------------------------------- OPT-04


def run_impact(ctx: Ctx) -> Output:
    s, no = _reader(ctx)
    if no:
        return no
    run, no = _run(ctx)
    if no:
        return no
    c = _selected(run)
    rows = []
    for k in c["verified"]["kpis"]:
        if k["unit"] != "currency":
            continue
        rows.append(
            {
                "figure": k["label"],
                "window": k["window_label"],
                "no_action": k["baseline"]["covered"],
                "option": k["scenario"]["covered"],
                "change": k["delta"]["covered"],
                "value_class": "SIMULATION",
            }
        )
    out = Output(
        data_status="QUALIFIED",
        rows=rows,
        render={
            "tile_type": "table",
            "columns": [
                {"key": "figure", "label": "Figure"},
                {"key": "window", "label": "Window"},
                {"key": "no_action", "label": "No action", "format": "money"},
                {"key": "option", "label": "Option", "format": "money"},
                {"key": "change", "label": "Change", "format": "money"},
            ],
        },
        title="Optimization impact",
        subtitle=f"{c['label']} against no action · group P&L, cash and balance sheet",
        value_class="SIMULATION",
        series=[{"name": "figures", "value_class": "SIMULATION"}],
    )
    return _common(ctx, out, run, s)


# ----------------------------------------------------------------------------------------------- OPT-05


def run_evidence(ctx: Ctx) -> Output:
    s, no = _reader(ctx)
    if no:
        return no
    run, no = _run(ctx)
    if no:
        return no
    _f, _r, service, _st = _opt()
    c = _selected(run)
    ev = service.candidate_evidence(
        ctx.tenant.tenant_id, ctx.user_id, c["candidate_id"]
    )
    rows = [
        {
            "check": x["id"].replace("_", " ").lower(),
            "level": x["level"].replace("_", " ").lower(),
            "status": x["status"],
            "detail": x["detail"],
            "value_class": "CALCULATED",
        }
        for x in ev["candidate"]["receipt"]["controls"]
    ]
    out = Output(
        data_status="QUALIFIED",
        rows=rows,
        render={
            "tile_type": "table",
            "columns": [
                {"key": "check", "label": "Check"},
                {"key": "level", "label": "Level"},
                {"key": "status", "label": "Result"},
                {"key": "detail", "label": "What it checks"},
            ],
        },
        title="Optimization evidence",
        subtitle=f"Independent verification of {c['label'].lower()} · receipt {c['receipt_hash'][:12]} · "
        f"solver {run['solver_build'].get('scipy')} (HiGHS via scipy) · engine {run['engine_version']}",
        value_class="CALCULATED",
        series=[{"name": "checks", "value_class": "CALCULATED"}],
    )
    return _common(ctx, out, run, s)


# ----------------------------------------------------------------------------------------------- AIOPT-01


def run_advisor(ctx: Ctx) -> Output:
    s, no = _reader(ctx)
    if no:
        return no
    run, no = _run(ctx)
    if no:
        return no
    c = _selected(run)
    if c["status"] != "VERIFIED":
        out = not_ready(
            "No verified option to explain: "
            + (
                "no intervention is required."
                if c["status"] == "NO_ACTION_REQUIRED"
                else "every option is blocked."
            )
        )
        return _common(ctx, out, run, s)
    from auto_ontology.server.optimization import agent  # noqa: PLC0415

    b = agent.brief(ctx.tenant.tenant_id, ctx.user_id, c["candidate_id"], record=False)
    rows = [
        {
            "finding": f["statement"],
            "kind": "verified figure",
            "value_class": "CALCULATED",
        }
        for f in b["output"]["verified_facts"]
    ][:2] + [
        {"finding": r, "kind": "risk (rule)", "value_class": "CALCULATED"}
        for r in b["output"]["risk_flags"][:1]
    ]
    out = Output(
        data_status="QUALIFIED",
        rows=rows,
        render={
            "tile_type": "table",
            "columns": [
                {"key": "finding", "label": "Finding"},
                {"key": "kind", "label": "Kind"},
            ],
        },
        title="AI decision advisor",
        subtitle="At most three evidenced implications · rule-based pack, no language model ran · "
        + b["abstention_reason"][:80],
        value_class="CALCULATED",
        series=[{"name": "findings", "value_class": "CALCULATED"}],
    )
    return _common(ctx, out, run, s)
