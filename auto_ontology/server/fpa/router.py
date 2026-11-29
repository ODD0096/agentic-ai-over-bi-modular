"""The Budgeting & FP&A API (``/api/fpa/…``; spec v2.0 M3; DESIGN §8).

Mounted with the organisation scope dependency, like Work: 401 without a signed identity, 403 without an
organisation. Every handler then checks, on the server: the module is on for the organisation, the person holds the
FP&A permission, and their data scope (``scope.require``). Errors carry ``detail.code`` from the spec's list
(NOT_FOUND, ACCESS_DENIED, MISSING_INPUT, STALE_VERSION, NOT_COMPARABLE, HARD_CONTROL_FAILED, REVIEW_PENDING,
RUN_FAILED, SOURCE_NOT_LICENSED) — never a 200 with a made-up zero.
"""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from auto_ontology.server.work import permissions

from . import (admin, control, data, forecast, intercompany, model, overview, peers, plans, predictive_link, scenarios, scope as sc, settings,
               variance, variance_cases, variance_contract, workforce, workspaces, ws5)

router = APIRouter()


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _who(request: Request) -> tuple[str, str]:
    s = getattr(request.state, "tenant_scope", None)
    if s is None:
        raise HTTPException(401, "Sign in first.")
    return s.tenant_id, s.user_id


async def _run(fn: Callable[..., Any], *a: Any, **kw: Any) -> Any:
    def go() -> Any:
        try:
            return fn(*a, **kw)
        except data.NeedsSetup as exc:
            raise HTTPException(409, {"code": "MISSING_INPUT", "message": str(exc), "needs_setup": True}) from exc
    return await run_in_threadpool(go)


async def _scope(request: Request, perm: str = "fpa:read", need_scope: bool = True) -> sc.Scope:
    t, u = _who(request)
    return await run_in_threadpool(sc.require, t, u, perm, need_scope=need_scope)


# ----------------------------------------------------------------------------------------------- context and overview


@router.get("/fpa/context")
async def get_context(request: Request) -> dict:
    s = await _scope(request, need_scope=False)
    return await _run(overview.context, s.tenant_id, s)


@router.get("/fpa/overview")
async def get_overview(request: Request) -> dict:
    t, u = _who(request)
    s = await run_in_threadpool(sc.require, t, u, "fpa:read", need_scope=False)
    if s.empty:
        return {"dashboards": [], "tiles": [], "empty": "You have no FP&A data scope yet: ask your administrator."}
    return await _run(overview.overview, t, s)


# ----------------------------------------------------------------------------------------------- planning


@router.get("/fpa/planning/budget")
async def get_budget(request: Request, fiscal_year: int | None = None) -> dict:
    s = await _scope(request)
    return await _run(plans.budget_view, s.tenant_id, s, fiscal_year)


class LineChange(_In):
    entity_id: str
    bu_id: str
    cost_center_id: str
    account_id: str
    period: str
    amount: float
    expected_version: int | None = None


class LinesIn(_In):
    plan_id: str
    changes: list[LineChange] = Field(min_length=1, max_length=2000)
    reason: str = ""


@router.post("/fpa/planning/budget/lines")
async def post_lines(body: LinesIn, request: Request) -> dict:
    s = await _scope(request, "fpa:plan:edit")
    return await _run(plans.edit_lines, s.tenant_id, s, body.plan_id, [c.model_dump() for c in body.changes], body.reason)


class SpreadIn(_In):
    plan_id: str
    entity_id: str
    bu_id: str
    cost_center_id: str
    account_id: str
    total: float
    method: str = "profile"
    reason: str = ""


@router.post("/fpa/planning/budget/spread")
async def post_spread(body: SpreadIn, request: Request) -> dict:
    s = await _scope(request, "fpa:plan:edit")
    key = {k: getattr(body, k) for k in ("entity_id", "bu_id", "cost_center_id", "account_id")}
    return await _run(plans.spread_line, s.tenant_id, s, body.plan_id, key, body.total, body.method, body.reason)


class SubmissionIn(_In):
    state: str
    note: str = ""


@router.post("/fpa/planning/budget/submissions/{plan_id}/{bu_id}")
async def post_submission(plan_id: str, bu_id: str, body: SubmissionIn, request: Request) -> dict:
    s = await _scope(request)
    return await _run(plans.set_submission, s.tenant_id, s, plan_id, bu_id, body.state, body.note)


@router.get("/fpa/planning/budget/line")
async def get_budget_line(request: Request, plan_id: str, entity_id: str, bu_id: str, cost_center_id: str,
                          account_id: str) -> dict:
    """The Budget Line Inspector: the line's months, last year's actuals of the same line, owner and history."""
    s = await _scope(request)

    def go() -> dict:
        h = data.hierarchy(s.tenant_id)
        if not s.allows(entity_id, bu_id, cost_center_id, h):
            raise HTTPException(404, {"code": "NOT_FOUND", "message": "No such line in your scope."})
        ls = [r for r in plans.lines(s.tenant_id, plan_id) if (r["entity_id"], r["bu_id"], r["cost_center_id"],
                                                                 r["account_id"]) == (entity_id, bu_id, cost_center_id,
                                                                                      account_id)]
        acts = [r for r in data.read(s.tenant_id, "pl_actual") if (r["entity_id"], r["bu_id"], r["cost_center_id"],
                                                                   r["account_id"]) == (entity_id, bu_id, cost_center_id,
                                                                                        account_id)]
        by: dict[str, float] = {}
        for r in acts:
            by[r["period"]] = by.get(r["period"], 0.0) + float(r["amount"])
        events = plans.store.q("SELECT occurred_at, actor_id, event_type, reason FROM work_event WHERE tenant_id=%s AND "
                               "correlation_id=%s ORDER BY id DESC LIMIT 20", (s.tenant_id, f"fpa-plan:{plan_id}"))
        from auto_ontology.server.work import items  # noqa: PLC0415

        events = items.label_actors(s.tenant_id, events)  # names, never raw ids (UI/UX audit)
        acc = data.accounts(s.tenant_id).get(account_id, {})
        return {"lines": ls, "actuals": dict(sorted(by.items())), "account": acc,
                "cost_center": h["cost_centers"].get(cost_center_id), "business_unit": h["bus"].get(bu_id),
                "history": events,
                "formula": "Monthly amounts entered or spread by the budget owner; the year is their sum (no plug)."}
    return await _run(go)


@router.get("/fpa/planning/forecast")
async def get_forecast(request: Request, entity_id: str | None = None) -> dict:
    s = await _scope(request)

    def go() -> dict:
        choice = model.plan_choice(s.tenant_id)
        pid = choice["plan_id"]
        out: dict[str, Any] = {"plan_id": pid, "plan_reason": choice["reason"],
                               "predictive": forecast.forecast_tab(s.tenant_id, s)}
        if pid:
            out["predictive_link"] = predictive_link.link_of(s.tenant_id, pid)
        if pid:
            if entity_id and not (s.all or entity_id in s.entities):
                raise HTTPException(404, {"code": "NOT_FOUND", "message": "No such entity in your scope."})
            if not entity_id and not s.all:
                raise HTTPException(403, {"code": "ACCESS_DENIED",
                                          "message": "The group statements need a group scope: choose one of your entities."})
            inp, res = model.run(s.tenant_id, pid)
            out["result_status"] = model.status(inp, res)
            out["plan"] = plans.store.q("SELECT id, name, status, created_at FROM fpa_plan WHERE tenant_id=%s AND id=%s",
                                        (s.tenant_id, pid), one=True)
            # TS-P1-05: no KPI figure from a result whose controls failed; the statements carry the failed checks
            out["kpis"] = None if out["result_status"]["status"] == "FAILED_CONTROL" else model.kpis(res, entity_id)
            out["statements"] = model.statements(res, entity_id)
            cut = inp.cutoff
            fy = int(cut[:4])
            bp = plans.budget_for_year(s.tenant_id, fy, ("approved", "published"))
            out["budget_reference"] = bp
            out["policies"] = inp.policies.to_dict()
        return out
    return await _run(go)


class PredictiveLinkIn(_In):
    forecast_run_id: int | None = None
    driver_id: str | None = None
    manual: bool = False
    reason: str


@router.post("/fpa/planning/forecast/{plan_id}/predictive-link")
async def post_predictive_link(plan_id: str, body: PredictiveLinkIn, request: Request) -> dict:
    """Name the official predictive run a draft forecast is built on (and the driver it feeds), or declare it is built
    without one (TS-P1-06); the W02 model-policy control checks this link."""
    s = await _scope(request)
    if body.manual:
        return await _run(predictive_link.declare_manual, s.tenant_id, s.user_id, plan_id, body.reason)
    if body.forecast_run_id is None or not body.driver_id:
        raise HTTPException(422, {"code": "MISSING_INPUT", "message": "Name the run and the driver it feeds."})
    return await _run(predictive_link.link_run, s.tenant_id, s.user_id, plan_id, body.forecast_run_id, body.driver_id,
                      body.reason)


@router.get("/fpa/ws5/{step}")
async def get_ws5_view(step: str, request: Request, process_id: str | None = None) -> dict:
    """WS5 Forecast / Latest Estimate: the read view of one screen (roll, drivers, owner, bridge, trigger, publish),
    from the three-statement plan, for the person's FP&A scope (group screens need a group-wide scope)."""
    s = await _scope(request)
    return await _run(ws5.view, s.tenant_id, s, step, process_id)


@router.get("/fpa/forecast/readiness")
async def get_forecast_readiness(request: Request) -> dict:
    """Official forecast and outlook readiness (read-only; never fabricates an official forecast)."""
    s = await _scope(request, need_scope=False)
    return await _run(forecast.readiness_for, s.tenant_id, s)


@router.get("/fpa/planning/forecast/passport/{mv_id}")
async def get_passport(mv_id: int, request: Request) -> dict:
    s = await _scope(request)
    if not forecast.may_read(s) or mv_id not in {r["model_version_id"] for r in await _run(forecast.official_runs,
                                                                                           s.tenant_id)}:
        raise HTTPException(404, {"code": "NOT_FOUND", "message": "No official run of that model version."})
    return await _run(forecast.passport, s.tenant_id, mv_id)


@router.get("/fpa/planning/scenarios")
async def get_scenarios(request: Request) -> dict:
    s = await _scope(request)
    return await _run(scenarios.scenarios_view, s.tenant_id, s)


class DeltasIn(_In):
    deltas: list[dict[str, Any]] = Field(default_factory=list, max_length=50)
    plan_id: str | None = None


@router.post("/fpa/scenarios/preview")
async def post_preview(body: DeltasIn, request: Request) -> dict:
    s = await _scope(request, "fpa:scenario:preview")
    return await _run(scenarios.preview, s.tenant_id, s, body.deltas, body.plan_id)


class ScenarioIn(_In):
    name: str
    kind: str = "custom"
    deltas: list[dict[str, Any]] = Field(default_factory=list, max_length=50)
    note: str = ""


@router.post("/fpa/scenarios")
async def post_scenario(body: ScenarioIn, request: Request) -> dict:
    s = await _scope(request, "fpa:scenario:save")
    return await _run(scenarios.save, s.tenant_id, s, body.name, body.kind, body.deltas, body.note)


class SensIn(_In):
    driver_ids: list[str] = Field(min_length=1, max_length=12)
    pct: float | None = None
    scenario_id: str | None = None


@router.post("/fpa/scenarios/sensitivity")
async def post_sensitivity(body: SensIn, request: Request) -> dict:
    s = await _scope(request, "fpa:scenario:preview")
    return await _run(scenarios.sensitivity, s.tenant_id, s, body.driver_ids, body.pct, body.scenario_id)


class TwoWayIn(_In):
    d1: str
    d2: str
    steps1: list[float] = Field(min_length=2, max_length=11)
    steps2: list[float] = Field(min_length=2, max_length=11)
    kpi: str = "ebitda_fy"
    scenario_id: str | None = None


@router.post("/fpa/scenarios/two-way")
async def post_two_way(body: TwoWayIn, request: Request) -> dict:
    s = await _scope(request, "fpa:scenario:preview")
    return await _run(scenarios.two_way, s.tenant_id, s, body.d1, body.d2, body.steps1, body.steps2, body.kpi,
                      body.scenario_id)


class McIn(_In):
    dists: dict[str, dict[str, Any]]
    corr: Any = None
    iterations: int = Field(1000, ge=100, le=20000)
    seed: int | None = None
    scenario_id: str | None = None


@router.post("/fpa/scenarios/montecarlo")
async def post_mc(body: McIn, request: Request) -> dict:
    s = await _scope(request, "fpa:scenario:preview")
    return await _run(scenarios.monte_carlo, s.tenant_id, s, body.dists, body.corr, body.iterations, body.seed,
                      body.scenario_id)


class OptIn(_In):
    problem: dict[str, Any]
    scenario_id: str | None = None


@router.post("/fpa/scenarios/optimize")
async def post_opt(body: OptIn, request: Request) -> dict:
    s = await _scope(request, "fpa:optimization:solve")
    return await _run(scenarios.optimise, s.tenant_id, s, body.problem, body.scenario_id)


class CompareIn(_In):
    scenario_ids: list[str] = Field(default_factory=list, max_length=6)
    objective: str = "ebitda"


@router.post("/fpa/scenarios/compare")
async def post_compare(body: CompareIn, request: Request) -> dict:
    s = await _scope(request)
    return await _run(scenarios.compare, s.tenant_id, s, body.scenario_ids, body.objective)


@router.get("/fpa/planning/workforce")
async def get_workforce(request: Request) -> dict:
    s = await _scope(request)
    return await _run(workforce.view, s.tenant_id, s)


@router.get("/fpa/workforce/positions")
async def get_positions(request: Request) -> list:
    s = await _scope(request)
    return await _run(workforce.positions_detail, s.tenant_id, s)


class HireIn(_In):
    entity_id: str
    bu_id: str
    department: str
    period: str
    fte: float
    reason: str


@router.post("/fpa/workforce/hire")
async def post_hire(body: HireIn, request: Request) -> dict:
    s = await _scope(request)
    return await _run(workforce.plan_hire, s.tenant_id, s, body.entity_id, body.bu_id, body.department, body.period,
                      body.fte, body.reason)


@router.get("/fpa/planning/drivers")
async def get_drivers(request: Request) -> dict:
    s = await _scope(request)
    return await _run(scenarios.drivers_view, s.tenant_id, s)


class DriverIn(_In):
    driver_id: str
    entity_id: str | None = None
    period_from: str
    value: float
    reason: str = ""
    expected_base_hash: str | None = None


@router.post("/fpa/drivers/test")
async def post_driver_test(body: DriverIn, request: Request) -> dict:
    s = await _scope(request, "fpa:scenario:preview")
    return await _run(scenarios.driver_test, s.tenant_id, s, body.driver_id, body.entity_id, body.period_from, body.value)


@router.post("/fpa/drivers/record")
async def post_driver_record(body: DriverIn, request: Request) -> dict:
    s = await _scope(request, "fpa:driver:record")
    return await _run(scenarios.driver_record, s.tenant_id, s, body.driver_id, body.entity_id or "*", body.period_from,
                      body.value, body.reason, body.expected_base_hash)


# ----------------------------------------------------------------------------------------------- control and variance


@router.get("/fpa/control")
async def get_control(request: Request, fiscal_year: int | None = None) -> dict:
    s = await _scope(request)
    return await _run(control.position, s.tenant_id, s, fiscal_year)


class TransferIn(_In):
    source_code: str
    dest_code: str
    amount: float = Field(gt=0)
    reason: str = ""
    idempotency_key: str = ""


@router.post("/fpa/control/transfer-preview")
async def post_transfer_preview(body: TransferIn, request: Request) -> dict:
    s = await _scope(request)
    return await _run(control.preview_transfer, s.tenant_id, s, body.source_code, body.dest_code, body.amount)


@router.post("/fpa/control/transfers")
async def post_transfer(body: TransferIn, request: Request) -> dict:
    s = await _scope(request)
    return await _run(control.request_transfer, s.tenant_id, s, body.source_code, body.dest_code, body.amount, body.reason,
                      body.idempotency_key)


@router.get("/fpa/variance")
async def get_variance(request: Request, period: str | None = None) -> dict:
    s = await _scope(request)
    return await _run(variance.view, s.tenant_id, s, period)


class ExplainIn(_In):
    text: str
    expected_version: int


@router.get("/fpa/variance/result", response_model=variance_contract.VarianceResult)
async def get_variance_result(request: Request, period: str | None = None) -> variance_contract.VarianceResult:
    """The cockpit's variance result in one shape (FF-V-04): the Performance & Variance dashboard's figures with their
    metric, unit, favourable direction, scope, period, comparison and plan version, coverage, residual, checks and
    evidence, for the reader's access and the dashboard's filters (``entity``, ``region``). Computes nothing of its own;
    a missing comparison is null with its coverage, never 0."""
    from auto_ontology.server import tenancy  # noqa: PLC0415
    from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415

    tenant = await run_in_threadpool(tenancy.require, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    pack = await run_in_threadpool(D.pack_for, tenant)
    return await run_in_threadpool(variance_contract.for_request, tenant, uid, period,
                                   D.filters_from(pack, request.query_params))


@router.get("/fpa/variance/cases")
async def get_variance_cases(request: Request) -> dict:
    """The WS4 variance worklist (FF-V-08a): the last closed month's cases, entity × P&L line against the budget
    version, read again on every call (new material lines open a case, changed source figures write a revision).
    Material = above the organisation's materiality on both counts, amount and share of budget; each case says why."""
    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenant = await run_in_threadpool(tenancy.require, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    return await run_in_threadpool(variance_cases.worklist, tenant, uid)


@router.get("/fpa/variance/cases/{case_id}")
async def get_variance_case(case_id: str, request: Request) -> dict:
    """One variance case with every revision (append-only), its measured drivers, its WS4 review so far and the steps
    this person may take on it now."""
    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenant = await run_in_threadpool(tenancy.require, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    return await run_in_threadpool(variance_cases.detail, tenant, uid, case_id)


@router.post("/fpa/variance/cases/{case_id}/review")
async def post_variance_case_review(case_id: str, body: dict[str, Any], request: Request) -> dict:
    """One WS4 review step on a case (FF-V-08b): ``reasons`` (each driver supported or unexplained, a note for every
    unexplained one), ``commentary`` (text and sources), ``ask_owner`` (a budget owner and a question),
    ``owner_answer`` (the asked owner only), ``accept`` (gate G1: Head of FP&A, never their own commentary, not on
    earlier figures) or ``return`` (with a reason). Needs ``expected_version``; every step is an audit event."""
    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenant = await run_in_threadpool(tenancy.require, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    return await run_in_threadpool(variance_cases.act, tenant, uid, case_id, body)


@router.post("/fpa/variance/{case_id}/explain")
async def post_explain(case_id: str, body: ExplainIn, request: Request) -> dict:
    s = await _scope(request)
    return await _run(variance.explain, s.tenant_id, s, case_id, body.text, body.expected_version)


# ----------------------------------------------------------------------------------------------- peers


@router.get("/fpa/peers/baskets")
async def get_baskets(request: Request) -> dict:
    s = await _scope(request)
    return await _run(peers.overview, s.tenant_id, s)  # PB3: fixture baskets only for a seat that configures FP&A


@router.get("/fpa/peers")
async def get_peers(request: Request, basket_id: str, reviewed_only: bool = False, fiscal_year: int | None = None) -> dict:
    s = await _scope(request)
    t, _ = _who(request)
    return await _run(peers.benchmark, t, basket_id, reviewed_only=reviewed_only, fiscal_year=fiscal_year, viewer=s)


class PeerReviewIn(_In):
    decision: str
    reason: str


@router.post("/fpa/peers/companies/{company_id}/review")
async def post_peer_review(company_id: str, body: PeerReviewIn, request: Request) -> dict:
    s = await _scope(request, "fpa:peer:review")
    return await _run(peers.review_company, s.tenant_id, s, company_id, body.decision, body.reason)


class MemberIn(_In):
    included: bool
    reason: str


@router.post("/fpa/peers/baskets/{basket_id}/members/{company_id}")
async def post_member(basket_id: str, company_id: str, body: MemberIn, request: Request) -> dict:
    s = await _scope(request)
    return await _run(peers.set_member, s.tenant_id, s, basket_id, company_id, body.included, body.reason)


@router.get("/fpa/peers/baskets/{basket_id}/notes")
async def get_peer_notes(basket_id: str, request: Request) -> dict:
    s = await _scope(request)
    return await _run(peers.latest_notes, s.tenant_id, s, basket_id)


@router.post("/fpa/peers/baskets/{basket_id}/notes")
async def post_peer_notes(basket_id: str, request: Request) -> dict:
    """Ask the peer analyst agent for comparability notes: a proposal for the reviewer, nothing is decided."""
    s = await _scope(request)
    return {"proposal": await _run(peers.propose_notes, s.tenant_id, s, basket_id)}


@router.get("/fpa/peers/facts/{fact_id:path}")
async def get_fact(fact_id: str, request: Request) -> dict:
    s = await _scope(request)
    return await _run(peers.fact_evidence, s.tenant_id, fact_id)


# ----------------------------------------------------------------------------------------------- workspaces and gates


@router.get("/fpa/workspaces/templates")
async def get_templates(request: Request) -> list:
    s = await _scope(request)
    return await _run(workspaces.catalog, s.tenant_id)


@router.post("/fpa/workspaces/plan")
async def post_plan(body: dict[str, Any], request: Request) -> dict:
    s = await _scope(request, "fpa:workspace:create")
    return await _run(workspaces.plan, s.tenant_id, s, body)


@router.post("/fpa/workspaces")
async def post_workspace(body: dict[str, Any], request: Request) -> dict:
    s = await _scope(request, "fpa:workspace:create")
    return await _run(workspaces.create, s.tenant_id, s, body)


@router.get("/fpa/workspaces")
async def list_workspaces(request: Request) -> list:
    s = await _scope(request)

    def go() -> list:
        rows = plans.store.q("SELECT * FROM fpa_workspace WHERE tenant_id=%s ORDER BY created_at DESC", (s.tenant_id,))
        out = []
        from auto_ontology.server.work import runtime  # noqa: PLC0415

        for w in rows:
            try:
                p = runtime.get_process(s.tenant_id, s.user_id, w["process_id"])
            except HTTPException:
                continue
            out.append({**w, "process_status": p["status"]})
        return out
    return await _run(go)


@router.get("/fpa/workspaces/{ws_id}")
async def get_workspace(ws_id: str, request: Request) -> dict:
    t, u = _who(request)
    await _scope(request, need_scope=False)
    return await _run(workspaces.view, t, u, ws_id)


@router.get("/fpa/head/queue")
async def get_head_queue(request: Request) -> dict:
    s = await _scope(request, "fpa:gate:approve:any", need_scope=False)
    return await _run(overview.head_queue, s.tenant_id, s)


# ----------------------------------------------------------------------------------------------- admin


@router.get("/fpa/admin/status")
async def get_admin_status(request: Request) -> dict:
    t, u = _who(request)
    await run_in_threadpool(permissions.need, t, u, "fpa:configure", "Only an administrator sees the FP&A set-up.")
    return await _run(admin.status, t)


class EnableIn(_In):
    on: bool
    reason: str


@router.post("/fpa/admin/enable")
async def post_enable(body: EnableIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(admin.set_enabled, t, u, body.on, body.reason)


class IcRuleIn(_In):
    rule_id: str = Field(min_length=1, max_length=60)
    seller: str
    buyer: str
    lines: list[str] = Field(min_length=2, max_length=12)
    amount: float | None = Field(default=None, ge=0)
    pct: float | None = None
    entity_id: str | None = None
    base_line: str | None = None
    periods: list[str] | None = None
    note: str | None = Field(default=None, max_length=500)
    reason: str


class ReasonIn(_In):
    reason: str


@router.get("/fpa/admin/intercompany")
async def get_intercompany(request: Request) -> dict:
    """The organisation's intercompany elimination rules and its latest declaration (rules, or certified none)."""
    t, u = _who(request)
    await run_in_threadpool(permissions.need, t, u, "fpa:configure", "Only an administrator sees the intercompany rules.")
    return {"rules": await _run(intercompany.rules, t), "declaration": await _run(intercompany.declaration, t)}


@router.post("/fpa/admin/intercompany/rules")
async def post_ic_rule(body: IcRuleIn, request: Request) -> dict:
    """Add or replace a balanced elimination rule (with a reason; audited)."""
    t, u = _who(request)
    rule = body.model_dump(exclude={"reason"})
    return await _run(intercompany.save_rule, t, u, rule, body.reason)


@router.delete("/fpa/admin/intercompany/rules/{rule_id}")
async def delete_ic_rule(rule_id: str, body: ReasonIn, request: Request) -> dict:
    t, u = _who(request)
    return await _run(intercompany.delete_rule, t, u, rule_id, body.reason)


@router.post("/fpa/admin/intercompany/certify-none")
async def post_ic_none(body: ReasonIn, request: Request) -> dict:
    """A named person certifies the entities do not trade with each other (refused while rules exist; audited)."""
    t, u = _who(request)
    return await _run(intercompany.certify_none, t, u, body.reason)


@router.get("/fpa/admin/checks")
async def get_checks(request: Request) -> list:
    t, u = _who(request)
    await run_in_threadpool(permissions.need, t, u, "fpa:configure", "Only an administrator runs the FP&A checks.")
    return await _run(admin.checks, t)


@router.get("/fpa/admin/settings")
async def get_settings(request: Request) -> dict:
    t, u = _who(request)
    await run_in_threadpool(permissions.need, t, u, "fpa:configure", "Only an administrator sees the FP&A settings.")
    return {**(await _run(settings.current, t)), "schema": settings.schema(), "history": await _run(settings.history, t)}


class SettingsIn(_In):
    settings: dict[str, Any]
    reason: str
    expected_version: int


@router.put("/fpa/admin/settings")
async def put_settings(body: SettingsIn, request: Request) -> dict:
    t, u = _who(request)
    await run_in_threadpool(permissions.need, t, u, "fpa:configure", "Only an administrator changes the FP&A settings.")
    out = await _run(settings.save, t, u, body.settings, body.reason, body.expected_version)
    model.clear(t)
    return out


@router.get("/fpa/admin/scopes")
async def get_scopes(request: Request) -> dict:
    t, u = _who(request)
    await run_in_threadpool(permissions.need, t, u, "fpa:configure", "Only an administrator sees FP&A scopes.")

    def go() -> dict:
        rows = plans.store.q("SELECT * FROM fpa_scope WHERE tenant_id=%s ORDER BY user_id, kind, ref", (t,))
        from auto_ontology.server.work import items  # noqa: PLC0415

        try:
            h = data.hierarchy(t)
            units = {"entities": [{"id": k, "name": v.get("entity_name")} for k, v in sorted(h["entities"].items())],
                     "business_units": [{"id": k, "name": v.get("bu_name"), "entity_id": v.get("entity_id")}
                                        for k, v in sorted(h["bus"].items())],
                     "cost_centers": [{"id": k, "name": v.get("cc_name"), "bu_id": v.get("bu_id")}
                                      for k, v in sorted(h["cost_centers"].items())]}
        except data.NeedsSetup:
            units = {"entities": [], "business_units": [], "cost_centers": []}
        return {"scopes": rows, "people": items.people(t), "roles": permissions.role_holders(t), "units": units,
                "role_labels": {k: v["label"] for k, v in permissions.ROLES.items()}, "me": u}
    return await _run(go)


class ScopeIn(_In):
    user_id: str
    kind: str
    ref: str = "*"
    on: bool = True
    reason: str


@router.post("/fpa/admin/scopes")
async def post_scope(body: ScopeIn, request: Request) -> dict:
    t, u = _who(request)
    await _run(sc.grant, t, u, body.user_id, body.kind, body.ref, body.on, body.reason)
    return {"ok": True}
