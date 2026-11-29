"""Predictive Intelligence API (`/api/predict/...`). Every route is scoped to the caller's organisation."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from auto_ontology.server import tenancy

from .access import forecast_reader
from . import chain, dataset, discovery, engines, external, forecasts, governance, lineage, pipeline, policy, progress, risk, store, tracking

router = APIRouter(dependencies=[Depends(forecast_reader)])


def _who(request: Request) -> tuple[tenancy.Tenant, str]:
    tenant = tenancy.require(request)
    return tenant, request.headers.get(tenancy.USER_HEADER) or ""


async def _call(fn, *a):  # noqa: ANN001, ANN202
    try:
        return await run_in_threadpool(fn, *a)
    except (ValueError, LookupError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/predict/overview")
async def overview(request: Request) -> dict[str, Any]:
    """Counts, your roles, the engines this deployment has and the settings (screening rule, thresholds)."""
    tenant, uid = await run_in_threadpool(_who, request)

    def build() -> dict[str, Any]:
        t = tenant.tenant_id
        c = lambda sql: store.q(sql, (t,), one=True)["n"]  # noqa: E731
        people = [p for p in tenancy._app_users() if (tenancy.for_user(p["id"]) is not None and tenancy.for_user(p["id"]).tenant_id == t)]
        return {
            "tenant": tenant.public(),
            "roles": sorted(governance.roles_of(t, uid)),
            "people": [{"user_id": p["id"], "email": p["email"], "roles": sorted(governance.roles_of(t, p["id"]) - {"admin"})} for p in people],
            "counts": {"candidates": c("SELECT count(*) AS n FROM pi_candidate WHERE tenant_id=%s AND status='candidate'"),
                       "specs": c("SELECT count(*) AS n FROM pi_spec WHERE tenant_id=%s"),
                       "experiments": c("SELECT count(*) AS n FROM pi_experiment WHERE tenant_id=%s"),
                       "awaiting_validation": c("SELECT count(*) AS n FROM pi_model_version WHERE tenant_id=%s AND status='submitted'"),
                       "in_production": c("SELECT count(*) AS n FROM pi_deployment WHERE tenant_id=%s AND status='active'")},
            "engines": [e.__dict__ for e in engines.engine_catalog(36)],
            "settings": store.settings(t),
        }

    return await run_in_threadpool(build)


@router.post("/predict/discover")
async def discover(request: Request) -> list[dict[str, Any]]:
    """Scan the organisation's ontology and data for prediction opportunities (proposals, not models)."""
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "model_developer", "admin")
    return await _call(discovery.discover, tenant, uid)


@router.get("/predict/candidates")
async def candidates(request: Request) -> list[dict[str, Any]]:
    tenant, _ = await run_in_threadpool(_who, request)
    return await run_in_threadpool(store.q, "SELECT * FROM pi_candidate WHERE tenant_id=%s ORDER BY status, id DESC", (tenant.tenant_id,))


@router.get("/predict/candidates/{cid}/history")
async def candidate_history(cid: int, request: Request) -> dict[str, Any]:
    """A forecast candidate's measured monthly history (its last 36 months), read from the target the scan measured.
    For the small history line on a scan card; a classification candidate has no series."""
    tenant, _ = await run_in_threadpool(_who, request)
    rows = await run_in_threadpool(store.q, "SELECT kind, target FROM pi_candidate WHERE id=%s AND tenant_id=%s", (cid, tenant.tenant_id))
    if not rows:
        raise HTTPException(404, "No such candidate.")
    if rows[0]["kind"] != "forecast":
        return {"periods": [], "values": [], "total_periods": 0}
    return await _call(discovery.history, tenant.catalog_database, rows[0]["target"])


class Reason(BaseModel):
    reason: str


@router.post("/predict/candidates/{cid}/dismiss")
async def dismiss(cid: int, body: Reason, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "model_developer", "admin")
    reason = governance._reason(body.reason)
    await run_in_threadpool(store.q, "UPDATE pi_candidate SET status='dismissed' WHERE id=%s AND tenant_id=%s", (cid, tenant.tenant_id))
    await run_in_threadpool(store.audit, tenant.tenant_id, uid, "candidate_dismissed", "candidate", cid, {"reason": reason})
    return {"id": cid, "status": "dismissed"}


class TargetScope(BaseModel):
    column: str = Field(min_length=1, max_length=120)
    value: str = Field(min_length=1, max_length=200)


class SpecBody(BaseModel):
    candidate_id: int
    name: str
    purpose: str
    business_definition: str
    business_owner_user_id: str
    business_unit: str = Field("Company-wide", min_length=2, max_length=80)
    # the one entity or segment this forecast covers; None: every row of the table
    target_scope: TargetScope | None = None
    horizon_months: int = Field(ge=1, le=24)
    frequency: Literal["monthly"] = "monthly"
    engines: list[str] = []
    interval_levels: list[int] = [80, 95]
    approval_tier: Literal[1, 2, 3] = 2
    # None: take the organisation's quality policy; a looser value needs an administrator and policy_deviation_reason
    min_improvement_vs_baseline: float | None = None
    holdout_tolerance: float | None = None
    max_coverage_gap: float | None = None
    max_abs_bias: float | None = None
    policy_deviation_reason: str | None = None
    retraining: Literal["propose_on_drift", "manual"] = "propose_on_drift"
    data_residency: str = "tenant region"
    availability_lag_days: int = 0
    # days after month end at which a forecast is decided; None: the typical publication delay
    forecast_cutoff_days: int | None = Field(default=None, ge=0, le=120)
    override_reason: str | None = None
    drivers: list["DriverIn"] = []


class DriverIn(BaseModel):
    label: str = Field(min_length=2, max_length=80)
    table: str
    date_column: str
    measure_column: str | None = None
    aggregation: Literal["sum", "avg", "count"] = "sum"
    per_day: bool = False
    semantics: Literal["flow", "stock"] = "flow"


SpecBody.model_rebuild()


@router.post("/predict/specs")
async def create_spec(body: SpecBody, request: Request) -> dict[str, Any]:
    """Configure a prediction from a candidate (a draft specification; an administrator approves it)."""
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "model_developer", "admin")
    governance.check_business_owner(uid, body.business_owner_user_id)

    def make() -> dict[str, Any]:
        cand = store.q("SELECT * FROM pi_candidate WHERE id=%s AND tenant_id=%s", (body.candidate_id, tenant.tenant_id), one=True)
        if not cand:
            raise LookupError("No such candidate")
        if cand["kind"] != "forecast":
            raise ValueError("Classification targets are proposed but not trainable in this release; start with a forecast.")
        scoped = {**cand["target"], "scope": body.target_scope.model_dump()} if body.target_scope else cand["target"]
        target = dataset.check_target(tenant.catalog_database, scoped)
        feasibility, feasibility_status = cand.get("feasibility"), cand["feasibility_status"]
        if body.target_scope:
            if not dataset.scope_value_exists(tenant.catalog_database, target):
                raise ValueError(f"{body.target_scope.column} has no rows for {body.target_scope.value!r}.")
            # the gates below judge the selected entity's own history, not the whole table's
            feasibility, feasibility_status = discovery._feasibility_forecast(
                tenant.catalog_database, target, store.settings(tenant.tenant_id), horizon=min(body.horizon_months, 12))
        if feasibility_status in ("insufficient", "rejected"):
            raise ValueError("The data does not support this candidate (feasibility: " + feasibility_status + ").")
        if feasibility_status == "below_screening_rule" and not (body.override_reason and len(body.override_reason.strip()) >= 8):
            raise ValueError("History is below the screening rule: give a reason to proceed anyway.")
        if feasibility_status == "below_criteria" and not (body.override_reason and len(body.override_reason.strip()) >= 8):
            raise ValueError("No model met the acceptance criteria in the pre-test: give a reason to build it anyway.")
        periods = int((feasibility or {}).get("periods") or 0)
        if periods and body.horizon_months > engines.max_horizon(periods):
            raise ValueError(f"With {periods} months of history the longest horizon that can be tested is "
                             f"{engines.max_horizon(periods)} months.")
        owner = tenancy.for_user(body.business_owner_user_id)
        if owner is None or owner.tenant_id != tenant.tenant_id:
            raise ValueError("The business owner must work for this organisation.")
        email = next((u["email"] for u in tenancy._app_users() if u["id"] == body.business_owner_user_id), body.business_owner_user_id)
        for d in body.drivers:  # every driver must be a real column of the organisation's own catalog
            dataset.check_target(tenant.catalog_database, {**d.model_dump(), "kind": "forecast", "grain": "month", "unit": ""})
        acc, prov = policy.acceptance_for(tenant.tenant_id, uid, body.model_dump(include=set(policy.ACCEPTANCE_KEYS)),
                                          body.policy_deviation_reason)
        cfg = {**body.model_dump(exclude={"candidate_id", "business_owner_user_id", "target_scope", "min_improvement_vs_baseline", "holdout_tolerance",
                                          "max_coverage_gap", "max_abs_bias", "policy_deviation_reason"}),
               "target": target, "use": cand["proposal"].get("use"),
               "business_owner": {"user_id": body.business_owner_user_id, "name": email},
               "acceptance": acc, "policy": prov}
        spec = store.q("INSERT INTO pi_spec (tenant_id, candidate_id, name, config, created_by) VALUES (%s,%s,%s,%s,%s) RETURNING *",
                       (tenant.tenant_id, cand["id"], body.name, store.j(cfg), uid), one=True)
        store.q("UPDATE pi_candidate SET status='selected' WHERE id=%s", (cand["id"],))
        store.audit(tenant.tenant_id, uid, "spec_created", "spec", spec["id"], {"candidate": cand["id"], "tier": body.approval_tier,
                                                                                   "policy_version": prov["policy_version"],
                                                                                   "looser_than_policy": prov["looser_than_policy"]})
        return spec

    return await _call(make)


@router.post("/predict/specs/{sid}/approve")
async def approve_spec(sid: int, body: Reason, request: Request) -> dict[str, Any]:
    """An administrator or approver who did not write it approves the prediction specification (target, horizon, owner,
    tier, acceptance criteria), with a reason."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(governance.approve_spec, tenant.tenant_id, uid, sid, body.reason)


class HorizonChange(BaseModel):
    horizon_months: int = Field(ge=1, le=24)
    reason: str


@router.post("/predict/specs/{sid}/horizon")
async def change_horizon(sid: int, body: HorizonChange, request: Request) -> dict[str, Any]:
    """Change the horizon of a specification that has no model yet (for instance after an experiment found it too long).
    The specification goes back to draft: an administrator approves it again."""
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "model_developer", "admin")
    reason = governance._reason(body.reason)

    def do() -> dict[str, Any]:
        s = governance._spec(tenant.tenant_id, sid)
        if store.q("SELECT 1 FROM pi_model_version WHERE spec_id=%s LIMIT 1", (sid,)):
            raise HTTPException(409, "This prediction already has models: a different horizon needs a new specification.")
        cand = store.q("SELECT feasibility FROM pi_candidate WHERE id=%s", (s["candidate_id"],), one=True)
        periods = int(((cand or {}).get("feasibility") or {}).get("periods") or 0)
        if periods and body.horizon_months > engines.max_horizon(periods):
            raise HTTPException(422, f"With {periods} months of history the longest horizon that can be tested is "
                                     f"{engines.max_horizon(periods)} months.")
        store.q("""UPDATE pi_spec SET config = jsonb_set(config, '{horizon_months}', to_jsonb(%s::int)), status='draft',
                   approved_by=NULL, approved_at=NULL WHERE id=%s""", (body.horizon_months, sid))
        store.audit(tenant.tenant_id, uid, "spec_horizon_changed", "spec", sid,
                    {"from": s["config"].get("horizon_months"), "to": body.horizon_months, "reason": reason})
        return governance._spec(tenant.tenant_id, sid)

    return await run_in_threadpool(do)


class AdminDecision(BaseModel):
    decision: Literal["approve", "reject"] = "approve"
    reason: str


@router.post("/predict/models/{mid}/admin-approve")
async def admin_approve(mid: int, body: AdminDecision, request: Request) -> dict[str, Any]:
    """Single-approver mode: an administrator approves or rejects a version, with a reason."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(governance.admin_approve, tenant.tenant_id, uid, mid, body.decision, body.reason)


class PolicyIn(BaseModel):
    policy: dict[str, float]
    reason: str
    expected_version: int = Field(ge=0)


@router.get("/predict/policy")
async def get_policy(request: Request) -> dict[str, Any]:
    """The organisation's forecast quality policy: the version in force, the editable fields with their limits, and
    the last versions (each with who, when and why)."""
    tenant, uid = await run_in_threadpool(_who, request)

    def q() -> dict[str, Any]:
        return {**policy.current(tenant.tenant_id), "fields": policy.fields(), "history": policy.history(tenant.tenant_id),
                "can_edit": "admin" in governance.roles_of(tenant.tenant_id, uid)}

    return await run_in_threadpool(q)


@router.put("/predict/policy")
async def put_policy(body: PolicyIn, request: Request) -> dict[str, Any]:
    """An administrator saves a new policy version. It applies to predictions configured from now on, never to ones
    already configured or approved."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(policy.save, tenant.tenant_id, uid, body.policy, body.reason, body.expected_version)


class ModeIn(BaseModel):
    mode: Literal["admin", "separated"]
    reason: str


@router.get("/predict/settings/approval-mode")
async def get_mode(request: Request) -> dict[str, Any]:
    tenant, _ = await run_in_threadpool(_who, request)
    return {"mode": await run_in_threadpool(governance.approval_mode, tenant.tenant_id)}


@router.put("/predict/settings/approval-mode")
async def put_mode(body: ModeIn, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(governance.set_approval_mode, tenant.tenant_id, uid, body.mode, body.reason)


@router.get("/predict/specs")
async def specs(request: Request) -> list[dict[str, Any]]:
    tenant, _ = await run_in_threadpool(_who, request)
    return await run_in_threadpool(store.q, """SELECT s.*, (SELECT count(*) FROM pi_experiment e WHERE e.spec_id=s.id) AS experiments,
               (SELECT model_version_id FROM pi_deployment d WHERE d.spec_id=s.id AND d.status='active' LIMIT 1) AS deployed_version
               FROM pi_spec s WHERE s.tenant_id=%s ORDER BY s.id DESC""", (tenant.tenant_id,))


class ExternalSwitch(BaseModel):
    enabled: bool
    reason: str


class ExternalCandidateIn(BaseModel):
    spec_id: int
    provider: str
    series_id: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=200)
    url: str | None = None
    reason: str


class ExternalDecision(BaseModel):
    step: Literal["owner_review", "licence"]
    decision: Literal["approve", "reject"]
    reason: str


class AutomlSwitch(BaseModel):
    enabled: bool
    reason: str


def _automl(tenant_id: str) -> dict[str, Any]:
    on = bool(store.settings(tenant_id).get("automl_pretest"))
    return {**engines.automl_state(None, on), "pretest_switch": on,
            "where": "Experiments run AutoGluon whenever the worker answers; the scan's pre-test only when switched on."}


def _set_automl(tenant_id: str, actor: str, on: bool, reason: str) -> dict[str, Any]:
    governance.need(tenant_id, actor, "admin")
    reason = governance._reason(reason)
    store.q("""INSERT INTO pi_setting (tenant_id, config, updated_by) VALUES (%s,%s,%s)
               ON CONFLICT (tenant_id) DO UPDATE SET config = pi_setting.config || EXCLUDED.config,
               updated_by=EXCLUDED.updated_by, updated_at=now()""", (tenant_id, store.j({"automl_pretest": on}), actor))
    store.audit(tenant_id, actor, "automl_pretest_switched", "setting", None, {"on": on, "reason": reason})
    return _automl(tenant_id)


@router.get("/predict/automl")
async def automl(request: Request) -> dict[str, Any]:
    """AutoGluon's state for the organisation: configured, reachable, version and models, and whether the scan's
    pre-test includes it."""
    tenant, _ = await run_in_threadpool(_who, request)
    return await run_in_threadpool(_automl, tenant.tenant_id)


@router.put("/predict/automl/switch")
async def automl_switch(body: AutomlSwitch, request: Request) -> dict[str, Any]:
    """An administrator includes AutoGluon in the scan's pre-test, or takes it out, with a reason."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(_set_automl, tenant.tenant_id, uid, body.enabled, body.reason)


@router.get("/predict/external/providers")
async def external_providers(request: Request) -> dict[str, Any]:
    """The allowlisted public providers for external drivers, with whether discovery is on and each provider's state."""
    tenant, _ = await run_in_threadpool(_who, request)
    return await run_in_threadpool(external.providers, tenant.tenant_id)


@router.put("/predict/external/switch")
async def external_switch(body: ExternalSwitch, request: Request) -> dict[str, Any]:
    """An administrator switches external driver discovery on or off for the organisation, with a reason."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(external.set_enabled, tenant.tenant_id, uid, body.enabled, body.reason)


@router.get("/predict/external/search")
async def external_search(request: Request, q: str = "", category: str | None = None) -> dict[str, Any]:
    """Search the live providers' public catalogs (filtered here; the query is never sent to a provider)."""
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "model_developer", "validator", "approver", "admin")
    return await run_in_threadpool(external.search, tenant.tenant_id, q[:80], category)


@router.get("/predict/external/candidates")
async def external_candidates(request: Request, spec_id: int | None = None) -> list[dict[str, Any]]:
    """External series proposed as drivers, with their flow; none of them is in a model."""
    tenant, _ = await run_in_threadpool(_who, request)
    return await run_in_threadpool(external.candidates, tenant.tenant_id, spec_id)


@router.post("/predict/external/candidates")
async def external_propose(body: ExternalCandidateIn, request: Request) -> dict[str, Any]:
    """Propose an external series as a candidate driver for a prediction, with a reason. It does not enter a model."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(external.propose, tenant.tenant_id, uid, body.model_dump())


@router.post("/predict/external/candidates/{cid}/decide")
async def external_decide(cid: int, body: ExternalDecision, request: Request) -> dict[str, Any]:
    """An administrator records the data owner review or the licence check of a candidate, with a reason."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(external.decide, tenant.tenant_id, uid, cid, body.step, body.decision, body.reason)


@router.get("/predict/specs/{sid}/progress")
async def spec_progress(sid: int, request: Request) -> dict[str, Any]:
    """Where one prediction stands on the five studio steps: done, current or to do, with what the rows say."""
    tenant, _ = await run_in_threadpool(_who, request)
    return await _call(progress.of, tenant.tenant_id, sid)


@router.post("/predict/specs/{sid}/experiments")
async def start_experiment(sid: int, request: Request) -> dict[str, Any]:
    """Run the pipeline: dataset, quality gate, engines, rolling backtests, robustness, explanations, model versions."""
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "model_developer", "admin")
    await run_in_threadpool(governance._spec, tenant.tenant_id, sid)
    return await run_in_threadpool(pipeline.start, tenant.tenant_id, sid, uid)


@router.get("/predict/experiments")
async def experiments(request: Request, spec_id: int | None = None) -> list[dict[str, Any]]:
    tenant, _ = await run_in_threadpool(_who, request)
    return await run_in_threadpool(store.q, """SELECT e.id, e.spec_id, s.name AS spec, e.status, e.steps, e.started_by, e.started_at, e.finished_at,
               e.error, e.mlflow_experiment, e.reason, e.dataset_id FROM pi_experiment e JOIN pi_spec s ON s.id=e.spec_id
               WHERE e.tenant_id=%s AND (%s::bigint IS NULL OR e.spec_id=%s) ORDER BY e.id DESC LIMIT 50""",
                                   (tenant.tenant_id, spec_id, spec_id))


def _risk_of(tenant_id: str, mv: dict[str, Any]) -> dict[str, Any]:
    """A version's model risk checks: those recorded at training, or for a version trained before they existed,
    measured now from its stored evidence against its specification's limits (in-sample fit is then not measured)."""
    ev = mv.get("evidence") or {}
    if ev.get("risk") is not None:
        return {"checks": ev["risk"], "recorded": True}
    spec = store.q("SELECT config FROM pi_spec WHERE id=%s AND tenant_id=%s", (mv["spec_id"], tenant_id), one=True)
    limits = {**policy.values(tenant_id), **((spec or {}).get("config") or {}).get("acceptance", {})}
    h = int((mv.get("params") or {}).get("horizon") or 12)
    return {"checks": risk.checks(mv["engine"], ev, limits, h), "recorded": False}


def _experiment_models(tenant_id: str, eid: int) -> list[dict[str, Any]]:
    rows = store.q("""SELECT id, spec_id, version_label, engine, is_baseline, params, metrics, status, created_by, created_at,
               evidence FROM pi_model_version WHERE experiment_id=%s AND tenant_id=%s
               ORDER BY is_baseline, (metrics->'rolling'->>'wape')::float""", (eid, tenant_id))
    ds_ids = {(r.get("evidence") or {}).get("dataset_id") for r in rows} - {None}
    months = {d["id"]: d for d in store.q("SELECT id, rows, first_period, last_period FROM pi_dataset WHERE id = ANY(%s)",
                                         (list(ds_ids),))} if ds_ids else {}
    out = []
    for r in rows:
        rk = _risk_of(tenant_id, r)
        ev = r.pop("evidence") or {}
        ds = months.get(ev.get("dataset_id"))
        out.append({**r, "acceptance": ev.get("acceptance"), "risk": rk["checks"], "risk_recorded": rk["recorded"],
                    "per_origin": [{"origin": p["origin"], "wape": p.get("wape")}
                                   for p in (ev.get("backtest") or {}).get("per_origin") or []],
                    "history": {"months": ds["rows"], "first": ds["first_period"], "last": ds["last_period"]} if ds else None})
    return out


@router.get("/predict/experiments/{eid}/models")
async def experiment_models(eid: int, request: Request) -> list[dict[str, Any]]:
    """The versions of one experiment with their acceptance and model risk checks (overfitting, origin stability, bias
    by segment, top-1/top-2 dependence, leakage)."""
    tenant, _ = await run_in_threadpool(_who, request)
    return await run_in_threadpool(_experiment_models, tenant.tenant_id, eid)


@router.get("/predict/models/{mid}")
async def model_passport(mid: int, request: Request) -> dict[str, Any]:
    """The model passport: purpose, data, method, backtests, benchmark, explanations, robustness, limits, governance."""
    tenant, _ = await run_in_threadpool(_who, request)
    return await _call(forecasts.passport, tenant, mid)


@router.get("/predict/models/{mid}/lineage")
async def model_lineage(mid: int, request: Request) -> dict[str, Any]:
    """Where a version's target and drivers come from: connector, database, schema, table and column resolved against
    the catalog, with the transformation, availability, unit, data owner and each driver's attribution share. Source
    details are redacted for people without a predictions role."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await _call(lineage.for_version, tenant, uid, mid)


@router.get("/predict/models/{mid}/chain")
async def model_chain(mid: int, request: Request) -> dict[str, Any]:
    """The full lineage of one model version, source to screen: inputs and their Terms, the frozen dataset month by month against the source now, the experiment, approvals, deployment, the official run and where it is read."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await _call(chain.for_version, tenant, uid, mid)


@router.get("/predict/models/{mid}/backtest")
async def model_backtest(mid: int, request: Request) -> dict[str, Any]:
    tenant, _ = await run_in_threadpool(_who, request)
    mv = await run_in_threadpool(store.q, "SELECT evidence FROM pi_model_version WHERE id=%s AND tenant_id=%s", (mid, tenant.tenant_id), True)
    if not mv:
        raise HTTPException(404, "No such model version.")
    return {"rows": mv["evidence"].get("backtest_rows", []), "holdout": mv["evidence"]["backtest"]["holdout"].get("rows", [])}


class Validation(BaseModel):
    checklist: list[dict[str, Any]]
    conclusion: Literal["pass", "fail"]
    reason: str


class Decision(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str


@router.post("/predict/models/{mid}/submit")
async def submit(mid: int, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(governance.submit, tenant.tenant_id, uid, mid)


@router.post("/predict/models/{mid}/validate")
async def validate(mid: int, body: Validation, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(governance.validate, tenant.tenant_id, uid, mid, body.checklist, body.conclusion, body.reason)


@router.post("/predict/models/{mid}/signoff")
async def signoff(mid: int, body: Decision, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(governance.signoff, tenant.tenant_id, uid, mid, body.decision, body.reason)


@router.post("/predict/models/{mid}/approve")
async def approve(mid: int, body: Decision, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(governance.approve, tenant.tenant_id, uid, mid, body.decision, body.reason)


@router.post("/predict/models/{mid}/deploy")
async def deploy(mid: int, body: Reason, request: Request) -> dict[str, Any]:
    """Production authorisation: pins this version for the prediction (blocked until every governance item passes)."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(governance.deploy, tenant.tenant_id, uid, mid, body.reason)


class Override(BaseModel):
    criterion: str
    reason: str


@router.post("/predict/models/{mid}/override")
async def override(mid: int, body: Override, request: Request) -> dict[str, Any]:
    """An administrator overrides one failed acceptance criterion with a written reason (never skips validation or approvals)."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(governance.override, tenant.tenant_id, uid, mid, body.criterion, body.reason)


class Rollback(BaseModel):
    to_version: int
    reason: str


@router.post("/predict/specs/{sid}/rollback")
async def rollback(sid: int, body: Rollback, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(governance.rollback, tenant.tenant_id, uid, sid, body.to_version, body.reason)


class RunBody(BaseModel):
    model_version_id: int | None = None


@router.post("/predict/specs/{sid}/forecast")
async def forecast(sid: int, body: RunBody, request: Request) -> dict[str, Any]:
    """A forecast run: official from the version in production (forecast operator, approver or administrator),
    otherwise exploratory (model team; labelled so)."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await _call(forecasts.run_forecast, tenant, uid, sid, body.model_version_id)


@router.get("/predict/publication")
async def publication_state(request: Request) -> dict[str, Any]:
    """How many official runs are published to the organisation's warehouse, pending or failed, and why (FF-PF-05)."""
    tenant, _ = await run_in_threadpool(_who, request)
    return await run_in_threadpool(forecasts.publication, tenant.tenant_id)


@router.post("/predict/publication/retry")
async def publication_retry(request: Request) -> dict[str, Any]:
    """Publish the official runs whose publication is pending or failed (forecast operator, approver or administrator)."""
    tenant, uid = await run_in_threadpool(_who, request)

    def go() -> dict[str, Any]:
        governance.need(tenant.tenant_id, uid, *governance.FORECAST_ROLES,
                        why="Publishing forecasts needs the role forecast operator, approver or administrator.")
        return {**forecasts.retry_publication(tenant), **forecasts.publication(tenant.tenant_id)}

    return await _call(go)


@router.get("/predict/forecasts")
async def forecast_catalog(request: Request) -> list[dict[str, Any]]:
    """The Forecast Catalog: approved predictions (and, for model teams, exploratory ones)."""
    tenant, uid = await run_in_threadpool(_who, request)
    return await run_in_threadpool(forecasts.catalog, tenant, uid)


@router.get("/predict/forecasts/{sid}")
async def forecast_explorer(sid: int, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_who, request)
    return await _call(forecasts.explorer, tenant, uid, sid)


@router.post("/predict/monitoring/run")
async def run_monitoring(request: Request) -> list[dict[str, Any]]:
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "model_developer", "validator", "approver", "admin")
    return await _call(forecasts.monitor, tenant, uid)


@router.get("/predict/monitoring")
async def monitoring(request: Request) -> list[dict[str, Any]]:
    tenant, _ = await run_in_threadpool(_who, request)
    rows = await run_in_threadpool(store.q, """SELECT DISTINCT ON (m.spec_id, m.check_name) m.*, s.name AS spec
               FROM pi_monitoring m JOIN pi_spec s ON s.id=m.spec_id WHERE m.tenant_id=%s
               ORDER BY m.spec_id, m.check_name, m.at DESC""", (tenant.tenant_id,))
    return [forecasts.honest_status(r) for r in rows]


@router.get("/predict/audit")
async def audit(request: Request) -> list[dict[str, Any]]:
    tenant, _ = await run_in_threadpool(_who, request)
    return await run_in_threadpool(store.q, "SELECT * FROM pi_audit WHERE tenant_id=%s ORDER BY at DESC LIMIT 200", (tenant.tenant_id,))


class RoleBody(BaseModel):
    user_id: str
    role: Literal["model_developer", "validator", "approver", "forecast_operator"]
    on: bool = True


@router.put("/predict/roles")
async def set_role(body: RoleBody, request: Request) -> dict[str, Any]:
    """Administrators: grant or remove a model-governance role (developer, validator, approver, forecast operator) of
    another person (nobody grants themselves a role)."""
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.assign_role, tenant.tenant_id, uid, body.user_id, body.role, body.on)
    return {"ok": True}


@router.post("/predict/demo/reset")
async def demo_reset(request: Request) -> dict[str, Any]:
    """Synthetic demo organisations only: remove every prediction object to start the demo again (audit is kept)."""
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "admin")
    try:
        return await run_in_threadpool(store.reset_demo, tenant, uid)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc


@router.get("/predict/models")
async def list_models(request: Request) -> list[dict[str, Any]]:
    """Model versions that are candidates or further along (baselines are references and stay in their experiment)."""
    tenant, _ = await run_in_threadpool(_who, request)
    return await run_in_threadpool(store.q, """SELECT mv.id, mv.spec_id, s.name AS spec, mv.experiment_id, mv.version_label, mv.engine, mv.status,
               mv.metrics, mv.evidence->'acceptance' AS acceptance, mv.created_by, mv.created_at,
               COALESCE((SELECT jsonb_agg(jsonb_build_object('criterion', o.criterion, 'by', o.by_user, 'reason', o.reason, 'at', o.at))
                         FROM pi_override o WHERE o.model_version_id = mv.id), '[]'::jsonb) AS overrides
               FROM pi_model_version mv JOIN pi_spec s ON s.id = mv.spec_id
               WHERE mv.tenant_id=%s AND NOT mv.is_baseline ORDER BY mv.spec_id, mv.id""", (tenant.tenant_id,))


class ManualTarget(BaseModel):
    name: str
    business_definition: str
    table: str
    date_column: str
    measure_column: str
    aggregation: Literal["sum", "avg", "count"] = "sum"
    semantics: Literal["flow", "stock"] = "flow"
    per_day: bool = False
    unit: str
    horizon_months: int = Field(6, ge=1, le=24)


@router.post("/predict/candidates")
async def define_candidate(body: ManualTarget, request: Request) -> dict[str, Any]:
    """Define a forecast target yourself (checked against the catalog, feasibility measured on the data)."""
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "model_developer", "admin")
    t = body.model_dump(exclude={"name", "business_definition", "horizon_months"})
    return await _call(discovery.manual, tenant, uid, body.name, body.business_definition, t, body.horizon_months)


# ----------------------------------------------------------------------------------------------- MLflow

MODEL_ROLES = ("model_developer", "validator", "approver", "admin")


@router.get("/predict/mlflow")
async def mlflow_status(request: Request) -> dict[str, Any]:
    """This organisation's MLflow workspace: experiments, runs, registered models and links into the MLflow screens."""
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, *MODEL_ROLES)
    try:
        return await run_in_threadpool(tracking.status, tenant.tenant_id)
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "note": f"MLflow could not be reached: {exc}"}


@router.post("/predict/mlflow/sync")
async def mlflow_sync(request: Request) -> dict[str, Any]:
    """Log every model version, deployment and monitoring check that is not in MLflow yet."""
    tenant, uid = await run_in_threadpool(_who, request)
    await run_in_threadpool(governance.need, tenant.tenant_id, uid, "model_developer", "admin")
    done = await run_in_threadpool(tracking.sync, tenant.tenant_id)
    store.audit(tenant.tenant_id, uid, "mlflow_sync", "workspace", tracking.workspace(tenant.tenant_id), done)
    return {**done, **(await run_in_threadpool(tracking.status, tenant.tenant_id))}
