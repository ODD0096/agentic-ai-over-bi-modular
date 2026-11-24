"""Constraint optimisation of liquidity levers (capex deferral, discretionary opex cuts) with scipy HiGHS.

DESIGN §5.3, spec L5 (M05-F04), FIN-09; hardened for the Decision Optimization Engine (spec 02 §1.3, slice O1).
Rules it keeps:

- The constraint is never relaxed: every entity's closing cash >= its cash floor in every modelled month, with the
  group facility drawn at most ``max_facility`` (default: the facility limit; 0 = no facility usage).
- **Explicit scope** (OPT-R01): every lever names its ``entities``; there is no all-entities default. The caller
  (the governed service, or the legacy façade) resolves them from the person's FP&A scope.
- **Deferral is a move, never a removal** (OPT-R02/R03): ``mode`` is required. ``defer`` moves every deferred unit to
  ``period + defer_months``; a destination outside the modelled months is refused (``DEFERRED_OUTSIDE_HORIZON``),
  never silently dropped. ``cancel`` removes spend and needs ``cancellation_authorized: true`` (P1 in the governed
  product; never a default).
- **Only evidenced discretionary opex** (OPT-R04): ``opex_cut`` needs ``max_cut`` — the discretionary, uncommitted
  amount per entity and month (from an approved eligibility record); a bare percentage of all other opex is refused
  (``UNVERIFIED_LEVER_ELIGIBILITY``). ``max_cut_pct`` may only cap it further.
- **Objectives say what they are** (OPT-R05, §5.2): ``min_intervention_amount`` (the weighted quantity of currency
  units moved — not an economic cost; alias ``min_intervention``), ``min_ebitda_disruption`` (the absolute change in
  EBITDA over the reporting months, its coefficients measured on the engine, never caller-given; alias
  ``min_ebitda_loss``), ``max_net_cash_end`` (group cash net of the facility at the last modelled month). The reported
  ``objective_value`` is always recomputed from the engine re-run; the LP's own figure is shown beside it with the gap.
- **Truthful status** (OPT-R06/R07/R15/R16): ``solver_status`` (the surrogate LP), ``verification_status`` (the engine
  re-run), ``optimality_claim`` (never "global": ``SURROGATE_OPTIMUM_FINANCE_VERIFIED`` at best) and ``outcome``
  (``NO_ACTION_REQUIRED`` when the base already satisfies every constraint and the objective asks for no more;
  ``NO_FEASIBLE_IN_SURROGATE`` — not a proof that no plan exists; ``NO_VERIFIED_CANDIDATE`` after a time limit,
  cancellation or failed verification). ``solution_status`` keeps the legacy values for the compatibility endpoint.
- **Bounded** (OPT-R08): at most ``MAX_LEVERS`` levers and ``max_evaluations`` engine runs, a wall-clock limit checked
  inside the finite-difference loop, and an optional ``cancel`` callable.
- **Replayable** (OPT-R14): the result carries the solver build (scipy, HiGHS as bundled by scipy, numpy, python,
  platform) and the engine version; the same input and problem give the same ``run_id`` and values.
- The LP is built from the engine itself. Within the bounds the model is linear in these levers except for the tax
  floor and the interest on facility balances, so each lever's effect on every entity-month is measured by finite
  differences (one engine run per lever, a secant to its far bound). With U = cash the entity would hold without
  facility movements, the facility balance is max(0, floor + opening facility - U); one auxiliary variable per
  entity-month keeps their sum within the cap. Every solution is re-run through the engine and checked (cash floor,
  unfunded shortfall, facility cap, the engine's tie-out checks); when it does not verify the LP is re-linearised
  around it and the surrogate's floors are tightened by the observed miss (at most ``MAX_ROUNDS``) — the true floor
  stays the test, nothing is relaxed.
"""

from __future__ import annotations

import math
import platform
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
import scipy
from scipy.optimize import linprog

from .statements import (
    ENGINE_VERSION,
    TOLERANCE,
    EngineInputError,
    ModelInput,
    ModelResult,
    add_months,
    hash_obj,
    run,
)

SOLVER = f"scipy-highs {scipy.__version__}"
SOLVER_BUILD = {
    "scipy": scipy.__version__,
    "numpy": np.__version__,
    "highs": "bundled with scipy (scipy.optimize.linprog method='highs')",
    "python": platform.python_version(),
    "platform": f"{platform.system()}-{platform.machine()}",
}
OBJECTIVES = ("min_intervention_amount", "min_ebitda_disruption", "max_net_cash_end")
OBJECTIVE_ALIASES = {"min_intervention": "min_intervention_amount", "min_ebitda_loss": "min_ebitda_disruption"}
OBJECTIVE_LABELS = {
    "min_intervention_amount": "Least weighted amount of lever changes (a quantity of currency units moved, not an "
                               "economic cost)",
    "min_ebitda_disruption": "Least absolute EBITDA change over the reporting months (measured on the engine)",
    "max_net_cash_end": "Most group cash net of the facility at the last modelled month",
}
LEVER_KINDS = ("capex_deferral", "opex_cut")
MAX_ROUNDS = 5
MAX_LEVERS = 600
MAX_EVALUATIONS = 5000
_VERIFY_KPIS = ("ebitda_fy", "net_profit_fy", "closing_cash_end", "min_closing_cash", "facility_end",
                "unfunded_shortfall_peak")


@dataclass(frozen=True)
class _Lever:
    kind: str
    entity_id: str
    period: str
    upper: float
    weight: float


class _Stop(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _number(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise EngineInputError(f"{what} must be a finite number, got {value!r}")
    return float(value)


def canonical_objective(name: Any) -> str:
    name = OBJECTIVE_ALIASES.get(name, name)
    if name not in OBJECTIVES:
        raise EngineInputError(f"objective must be one of {', '.join(OBJECTIVES)}")
    return str(name)


def _scope(inp: ModelInput, spec: Mapping[str, Any], kind: str) -> tuple[list[str], list[str]]:
    entities = spec.get("entities")
    if not entities or not isinstance(entities, (list, tuple)):
        raise EngineInputError(f"{kind}: name the entities explicitly (there is no all-entities default)",
                               code="SCOPE_REQUIRED")
    if len(set(entities)) != len(entities):
        raise EngineInputError(f"{kind}: an entity is listed twice")
    for eid in entities:
        inp.entity(eid)
    periods = spec.get("periods") or list(inp.periods)
    if len(set(periods)) != len(periods):
        raise EngineInputError(f"{kind}: a period is listed twice")
    bad = [p for p in periods if p not in inp.periods]
    if bad:
        raise EngineInputError(f"{kind}: periods {bad} are not modelled forward periods", code="CLOSED_PERIOD"
                               if any(p <= inp.cutoff for p in bad) else "INVALID_INPUT")
    return list(entities), list(periods)


def _cap_table(spec: Mapping[str, Any], key: str, what: str) -> dict[str, dict[str, float]]:
    table = spec.get(key)
    if not isinstance(table, Mapping):
        raise EngineInputError(f"{what} must map entity -> period -> amount")
    out: dict[str, dict[str, float]] = {}
    for eid, rows in table.items():
        if not isinstance(rows, Mapping):
            raise EngineInputError(f"{what} for {eid} must map period -> amount")
        for p, v in rows.items():
            amount = _number(v, f"{what} {eid} {p}")
            if amount < 0:
                raise EngineInputError(f"{what} for {eid} {p} must be >= 0")
            out.setdefault(str(eid), {})[str(p)] = amount
    return out


def _levers(inp: ModelInput, base: ModelResult, problem: Mapping[str, Any]) -> tuple[list[_Lever], dict[str, Any]]:
    variables = problem.get("variables") or {}
    if not isinstance(variables, Mapping):
        raise EngineInputError("variables must map lever kind -> settings")
    unknown = sorted(set(variables) - set(LEVER_KINDS))
    if unknown:
        raise EngineInputError(f"unknown lever kinds {unknown}; known: {', '.join(LEVER_KINDS)}")
    if not variables:
        raise EngineInputError("the problem needs at least one lever under variables", code="MISSING_INPUT")
    levers: list[_Lever] = []
    settings: dict[str, Any] = {}
    for kind in LEVER_KINDS:
        if kind not in variables:
            continue
        spec = variables[kind]
        if not isinstance(spec, Mapping):
            raise EngineInputError(f"{kind} needs its settings (entities, bounds, mode), not {spec!r}",
                                   code="MISSING_INPUT")
        if spec.get("ebitda_loss_per_unit") is not None:
            raise EngineInputError(f"{kind}: caller-given EBITDA loss coefficients are not accepted; "
                                   "min_ebitda_disruption measures EBITDA on the engine", code="UNAPPROVED_COEFFICIENTS")
        weight = _number(spec.get("weight", 1.0), f"{kind} weight")
        if weight < 0:
            raise EngineInputError(f"{kind} weight must be >= 0")
        entities, periods = _scope(inp, spec, kind)
        if kind == "capex_deferral":
            mode = spec.get("mode")
            if mode not in ("cancel", "defer"):
                raise EngineInputError("capex_deferral needs mode 'defer' (move spend later) or 'cancel' (remove "
                                       "it); there is no default", code="MISSING_INPUT")
            if mode == "cancel" and spec.get("cancellation_authorized") is not True:
                raise EngineInputError("cancelling capex needs cancellation authority (cancellation_authorized) "
                                       "and its penalty modelled; it is not a deferral", code="CANCEL_NOT_AUTHORIZED")
            months = int(_number(spec.get("defer_months", 3), "defer_months")) if mode == "defer" else None
            if mode == "defer" and months < 1:
                raise EngineInputError("defer_months must be >= 1")
            share = _number(spec.get("max_share", 1.0), "max_share")
            if not 0.0 <= share <= 1.0:
                raise EngineInputError("max_share must lie in [0, 1]")
            caps = _cap_table(spec, "max_amount", "capex max_amount") if spec.get("max_amount") is not None else None
            outside: list[str] = []
            for eid in entities:
                for p in periods:
                    upper = float(inp.capex.get(eid, {}).get(p, 0.0)) * share
                    if caps is not None:
                        upper = min(upper, (caps.get(eid) or {}).get(p, 0.0))
                    if upper <= 0:
                        continue
                    if mode == "defer" and add_months(p, months) not in inp.periods:
                        outside.append(f"{eid} {p}→{add_months(p, months)}")
                        continue
                    levers.append(_Lever(kind, eid, p, upper, weight))
            if outside:
                raise EngineInputError(
                    f"capex deferral would land outside the modelled months (last {inp.periods[-1]}): "
                    f"{', '.join(outside[:12])}{' …' if len(outside) > 12 else ''}. Deferral moves the obligation, "
                    "it never removes it: shorten defer_months or restrict the periods", code="DEFERRED_OUTSIDE_HORIZON")
            settings[kind] = {"mode": mode, "defer_months": months, "max_share": share,
                              "evidenced_caps": caps is not None}
        else:
            if spec.get("max_cut") is None:
                raise EngineInputError("opex_cut needs max_cut: the discretionary, uncommitted amount per entity and "
                                       "month from an approved eligibility record; a percentage of all other opex is "
                                       "not evidence that it can be cut", code="UNVERIFIED_LEVER_ELIGIBILITY")
            caps = _cap_table(spec, "max_cut", "max_cut")
            pct = None
            if spec.get("max_cut_pct") is not None:
                pct = _number(spec["max_cut_pct"], "max_cut_pct")
                if not 0.0 <= pct <= 100.0:
                    raise EngineInputError("max_cut_pct must lie in [0, 100]")
            stray = sorted({e for e in caps if e not in entities})
            if stray:
                raise EngineInputError(f"max_cut names entities outside the lever's scope: {stray}",
                                       code="SCOPE_DENIED")
            settings[kind] = {"max_cut_pct": pct}
            for eid in entities:
                for p in periods:
                    opex = -float(base.entities[eid]["other_opex"][p] or 0.0)
                    upper = (caps.get(eid) or {}).get(p, 0.0)
                    if upper > opex + TOLERANCE:
                        raise EngineInputError(f"max_cut for {eid} {p} must lie in [0, other_opex {opex:.2f}]")
                    if pct is not None:
                        upper = min(upper, opex * pct / 100.0)
                    if upper > 0:
                        levers.append(_Lever(kind, eid, p, upper, weight))
    if len(levers) > MAX_LEVERS:
        raise EngineInputError(f"{len(levers)} lever values exceed the limit of {MAX_LEVERS}: narrow the entities or "
                               "periods", code="QUOTA_EXCEEDED")
    return levers, settings


def apply_levers(inp: ModelInput, base: ModelResult, values: Mapping[str, Mapping[str, Mapping[str, float]]],
                 settings: Mapping[str, Any]) -> ModelInput:
    """The input with reported lever values applied (capex moved or removed; other_opex reduced in currency units)."""
    out = inp.copy()
    for kind, rows in values.items():
        for eid, by_p in rows.items():
            for p, amount in by_p.items():
                if amount <= 0:
                    continue
                if kind == "capex_deferral":
                    cap = out.capex.setdefault(eid, {})
                    cap[p] = max(0.0, cap.get(p, 0.0) - amount)
                    months = settings["capex_deferral"]["defer_months"]
                    if months:
                        target = add_months(p, months)
                        if target not in out.periods:  # refused up front; never a silent cancellation
                            raise EngineInputError(f"deferral target {target} is outside the modelled months",
                                                   code="DEFERRED_OUTSIDE_HORIZON")
                        cap[target] = cap.get(target, 0.0) + amount
                else:
                    index = base.entities[eid]["inflation_index"][p] or 1.0
                    series = out.entity(eid).drivers["other_opex"]
                    series[p] = max(0.0, series[p] - amount / index)
    return out


def _values(levers: list[_Lever], x: np.ndarray) -> dict[str, dict[str, dict[str, float]]]:
    out: dict[str, dict[str, dict[str, float]]] = {}
    for lever, amount in zip(levers, x, strict=True):
        if amount > 1e-6:
            out.setdefault(lever.kind, {}).setdefault(lever.entity_id, {})[lever.period] = float(amount)
    return out


def _apply(inp: ModelInput, base: ModelResult, levers: list[_Lever], x: np.ndarray,
           settings: Mapping[str, Any]) -> ModelInput:
    return apply_levers(inp, base, _values(levers, x), settings)


def _unfinanced(inp: ModelInput, result: ModelResult) -> np.ndarray:
    """U per entity-month: closing cash without the facility movements of the horizon."""
    return np.array([result.entities[e.entity_id]["closing_cash"][p] - result.entities[e.entity_id]["facility"][p]
                     + e.opening["facility"] for e in inp.entities for p in inp.periods])


def _ebitda(result: ModelResult, periods: list[str]) -> float:
    return float(sum(result.group["ebitda"][p] or 0.0 for p in periods))


class _Budget:
    def __init__(self, started: float, time_limit: float, max_evals: int,
                 cancel: Callable[[], bool] | None) -> None:
        self.started, self.time_limit, self.max_evals, self.cancel = started, time_limit, max_evals, cancel
        self.evaluations = 0

    def remaining(self) -> float:
        return self.time_limit - (time.monotonic() - self.started)

    def run(self, inp: ModelInput) -> ModelResult:
        if self.cancel is not None and self.cancel():
            raise _Stop("CANCELED")
        if self.remaining() <= 0:
            raise _Stop("TIME_LIMIT")
        if self.evaluations >= self.max_evals:
            raise _Stop("EVALUATION_LIMIT")
        self.evaluations += 1
        return run(inp, compute_hash=False)


def _linearise(inp: ModelInput, base: ModelResult, levers: list[_Lever], settings: Mapping[str, Any],
               x0: np.ndarray, window: list[str], budget: _Budget,
               cache: dict[Any, Any] | None) -> tuple[np.ndarray, np.ndarray, float, np.ndarray]:
    """U and windowed EBITDA at x0 with their finite-difference Jacobians (secant to each lever's far bound)."""
    key = (hash_obj({"levers": [lv.__dict__ for lv in levers], "settings": settings, "window": window}),
           np.round(x0, 6).tobytes())
    if cache is not None and key in cache:
        return cache[key]
    r0 = budget.run(_apply(inp, base, levers, x0, settings))
    u0, e0 = _unfinanced(inp, r0), _ebitda(r0, window)
    jac = np.zeros((len(u0), len(levers)))
    ejac = np.zeros(len(levers))
    for j, lever in enumerate(levers):
        step = lever.upper - x0[j] if lever.upper - x0[j] >= x0[j] else -x0[j]
        if abs(step) < 1e-9:
            continue
        x1 = x0.copy()
        x1[j] += step
        r1 = budget.run(_apply(inp, base, levers, x1, settings))
        jac[:, j] = (_unfinanced(inp, r1) - u0) / step
        ejac[j] = (_ebitda(r1, window) - e0) / step
    out = (u0, jac, e0, ejac)
    if cache is not None:
        cache[key] = out
    return out


def _solve(c: np.ndarray, a_ub: np.ndarray, b_ub: np.ndarray, bounds: list[tuple[float, float | None]],
           time_limit: float) -> Any:
    return linprog(c, A_ub=a_ub, b_ub=b_ub, bounds=bounds, method="highs",
                   options={"time_limit": max(0.01, time_limit), "presolve": True})


def _status(res: Any) -> str:
    return {0: "OPTIMAL", 1: "TIME_LIMIT", 2: "INFEASIBLE", 3: "UNBOUNDED"}.get(res.status, "ERROR")


def verify(inp: ModelInput, result: ModelResult, cap: float) -> dict[str, Any]:
    """The kernel's own feasibility check of an engine result (the governed service re-verifies independently)."""
    breaches = [{"entity_id": e.entity_id, "period": p, "closing_cash": result.entities[e.entity_id]["closing_cash"][p],
                 "floor": inp.policies.floor_for(e.entity_id)}
                for e in inp.entities for p in inp.periods
                if result.entities[e.entity_id]["closing_cash"][p] < inp.policies.floor_for(e.entity_id) - TOLERANCE]
    shortfall = max(result.group["unfunded_shortfall"][p] for p in inp.periods)
    drawn = max(result.group["facility"][p] for p in inp.periods)
    checks = {c["control_id"]: c["status"] for c in result.checks}
    ok = not breaches and shortfall <= TOLERANCE and drawn <= cap + TOLERANCE and result.ok
    return {"status": "PASS" if ok else "FAIL", "cash_floor_breaches": breaches[:50],
            "breach_count": len(breaches), "unfunded_shortfall_peak": shortfall, "max_facility_drawn": drawn,
            "facility_cap": cap, "checks": checks, "kpis": {k: result.kpi(k) for k in _VERIFY_KPIS}}


_verify = verify  # the previous private name, kept for callers


def objective_value(objective: str, inp: ModelInput, base: ModelResult, result: ModelResult,
                    values: Mapping[str, Mapping[str, Mapping[str, float]]], weights: Mapping[str, float],
                    window: list[str]) -> float:
    """The objective recomputed from lever values and an engine result (never copied from the LP)."""
    if objective == "min_intervention_amount":
        return float(sum(weights.get(kind, 1.0) * v for kind, rows in values.items() for by_p in rows.values()
                         for v in by_p.values()))
    if objective == "min_ebitda_disruption":
        return abs(_ebitda(result, window) - _ebitda(base, window))
    last = inp.periods[-1]
    return float(result.group["closing_cash"][last] - result.group["facility"][last])


def optimize(inp: ModelInput, problem: Mapping[str, Any], *, cancel: Callable[[], bool] | None = None,
             cache: dict[Any, Any] | None = None) -> dict[str, Any]:
    """Find lever values that keep every entity at or above its cash floor, best for the objective; return the
    statuses, the verified values, the verified objective, the explanation and the evidence (see the module doc).
    ``cache`` shares finite-difference linearisations between solves of the same levers on the same input."""
    started = time.monotonic()
    requested = problem.get("objective", "min_intervention_amount")
    objective = canonical_objective(requested)
    constraints = dict(problem.get("constraints") or {})
    if constraints.get("cash_floor", True) is not True:
        raise EngineInputError("the cash floor constraint cannot be switched off (it is never relaxed)")
    pol = inp.policies
    cap = pol.facility_limit
    if constraints.get("max_facility") is not None:
        cap = min(cap, _number(constraints["max_facility"], "max_facility"))
        if cap < 0:
            raise EngineInputError("max_facility must be >= 0")
    time_limit = _number(problem.get("time_limit_s", 10.0), "time_limit_s")
    if not 0 < time_limit <= 300:
        raise EngineInputError("time_limit_s must lie in (0, 300]")
    max_evals = int(_number(problem.get("max_evaluations", MAX_EVALUATIONS), "max_evaluations"))
    if not 1 <= max_evals <= MAX_EVALUATIONS:
        raise EngineInputError(f"max_evaluations must lie in [1, {MAX_EVALUATIONS}]")
    window = list(problem.get("report_periods") or inp.periods)
    if any(p not in inp.periods for p in window) or len(set(window)) != len(window):
        raise EngineInputError("report_periods must be distinct modelled forward periods")
    base = run(inp)
    levers, settings = _levers(inp, base, problem)
    weights_by_kind = {k: _number((problem["variables"][k] or {}).get("weight", 1.0), "weight") for k in settings}
    base_hash = base.input_hash
    run_id = hash_obj({"base_hash": base_hash, "problem": {
        "objective": objective, "variables": problem.get("variables"),
        "constraints": {"cash_floor": True, "max_facility": cap}, "time_limit_s": time_limit,
        "report_periods": window, "max_evaluations": max_evals}, "engine_version": ENGINE_VERSION, "solver": SOLVER})
    budget = _Budget(started, time_limit, max_evals, cancel)
    head: dict[str, Any] = {
        "objective": objective, "objective_requested": requested, "objective_label": OBJECTIVE_LABELS[objective],
        "solver": SOLVER, "solver_version": SOLVER, "solver_build": SOLVER_BUILD, "method": "LP surrogate "
        "(finite differences on the three-statement engine, HiGHS) with engine re-run verification",
        "engine_version": ENGINE_VERSION, "base_hash": base_hash, "run_id": run_id, "settings": settings,
        "constraints": {"cash_floor": "every entity, every modelled month", "max_facility": cap},
        "report_periods": window, "horizon": {"from": inp.periods[0], "to": inp.periods[-1],
                                              "months": len(inp.periods)},
        "consolidation": "ELIMINATIONS_APPLIED" if inp.eliminations else "NOT_CERTIFIED_NO_ELIMINATIONS",
        "lever_count": len(levers), "is_official": False,
        "kpis_before": {k: base.kpi(k) for k in _VERIFY_KPIS},
    }

    def usage(rounds: list[dict[str, Any]]) -> dict[str, Any]:
        return {"engine_evaluations": budget.evaluations + 1, "rounds": len(rounds), "levers": len(levers),
                "elapsed_s": round(time.monotonic() - started, 3), "time_limit_s": time_limit,
                "max_evaluations": max_evals}

    def stop(reason: str, rounds: list[dict[str, Any]], verification: dict[str, Any] | None = None) -> dict[str, Any]:
        legacy = "TIME_LIMIT" if reason in ("TIME_LIMIT", "EVALUATION_LIMIT") else "ERROR"
        what = {"TIME_LIMIT": f"the time limit of {time_limit:g} s was reached",
                "EVALUATION_LIMIT": f"the limit of {max_evals} engine runs was reached",
                "CANCELED": "the run was cancelled"}.get(reason, reason)
        return {**head, "solution_status": legacy, "solver_status": "TIME_LIMIT" if legacy == "TIME_LIMIT" else
                reason, "verification_status": "NOT_RUN" if verification is None else verification["status"],
                "optimality_claim": "NO_VALID_CANDIDATE", "outcome": "NO_VERIFIED_CANDIDATE", "stop_reason": reason,
                "values": None, "objective_value": None, "verified_incumbent": None,
                "explanation": f"Stopped: {what} before an engine-verified option was found. No unverified answer "
                               "is returned.", "verification": verification, "lp": {"rounds": rounds},
                "resource_usage": usage(rounds)}

    base_check = verify(inp, base, cap)
    if base_check["status"] == "PASS" and objective != "max_net_cash_end":
        return {**head, "solution_status": "NO_ACTION_REQUIRED", "solver_status": "NOT_RUN",
                "verification_status": "PASS", "optimality_claim": "NOT_APPLICABLE", "outcome": "NO_ACTION_REQUIRED",
                "values": {}, "objective_value": 0.0, "lever_total": 0.0,
                "explanation": "No intervention is required: the base already keeps every entity at or above its "
                               "cash floor in every modelled month within the facility cap, and every tie-out check "
                               "passes. No lever is proposed and no saving is claimed.",
                "verification": base_check, "kpis_after": base_check["kpis"], "lp": {"rounds": []},
                "objective_parity": {"status": "NOT_APPLICABLE"}, "resource_usage": usage([])}
    n, entities, periods = len(levers), inp.entities, inp.periods
    if n == 0:
        return {**head, "solution_status": "INFEASIBLE", "solver_status": "NOT_RUN",
                "verification_status": "FAIL", "optimality_claim": "NO_VALID_CANDIDATE",
                "outcome": "NO_FEASIBLE_IN_SURROGATE", "infeasibility_claim": "NO_LEVER_AVAILABLE", "values": None,
                "objective_value": None, "explanation": "The base breaches a constraint and no eligible lever value "
                "is available in the given scope. The constraint was not relaxed.", "verification": base_check,
                "lp": {"rounds": []}, "resource_usage": usage([])}
    m = len(entities) * len(periods)
    upper = np.array([lv.upper for lv in levers])
    floors = np.repeat([pol.floor_for(e.entity_id) for e in entities], len(periods))
    opening_facility = np.repeat([e.opening["facility"] for e in entities], len(periods))
    bounds: list[tuple[float, float | None]] = [(0.0, float(u)) for u in upper]
    bounds += [(0.0, None)] * m
    if not pol.auto_repay_facility:
        for i, e in enumerate(entities):
            bounds[n + i * len(periods)] = (float(e.opening["facility"]), None)
    weights = np.array([lv.weight for lv in levers])
    x0 = np.zeros(n)
    rounds: list[dict[str, Any]] = []
    check: dict[str, Any] | None = None
    margin = 0.0  # tightens the surrogate's floors after a near-miss re-run (never relaxes the true floor)
    try:
        for round_no in range(1, MAX_ROUNDS + 1):
            if budget.remaining() <= 0:
                return stop("TIME_LIMIT", rounds, check)
            u0, jac, _e0, ejac = _linearise(inp, base, levers, settings, x0, window, budget, cache)
            # rows: -J x - f <= u0 - J x0 - floor - F0 (one per entity-month); sum_e f <= cap (one per month)
            a_floor = np.hstack([-jac, -np.eye(m)])
            b_floor = u0 - jac @ x0 - floors - opening_facility - margin
            a_cap = np.zeros((len(periods), n + m))
            for t in range(len(periods)):
                for i in range(len(entities)):
                    a_cap[t, n + i * len(periods) + t] = 1.0
            rows, rhs = [a_floor, a_cap], [b_floor, np.full(len(periods), cap)]
            if not pol.auto_repay_facility:  # without repayment the balance never falls
                mono = np.zeros((len(entities) * (len(periods) - 1), n + m))
                r = 0
                for i in range(len(entities)):
                    for t in range(1, len(periods)):
                        mono[r, n + i * len(periods) + t - 1], mono[r, n + i * len(periods) + t] = 1.0, -1.0
                        r += 1
                rows.append(mono)
                rhs.append(np.zeros(len(mono)))
            a_ub, b_ub = np.vstack(rows), np.concatenate(rhs)
            if objective == "min_intervention_amount":
                c1 = weights
            elif objective == "min_ebitda_disruption":
                c1 = np.abs(ejac)
            else:  # max_net_cash_end: maximise the sum of U at the last month
                last = [i * len(periods) + len(periods) - 1 for i in range(len(entities))]
                c1 = -jac[last, :].sum(axis=0)
            c1_full = np.concatenate([c1, np.zeros(m)])
            res = _solve(c1_full, a_ub, b_ub, bounds, budget.remaining())
            status = _status(res)
            round_info: dict[str, Any] = {"round": round_no, "stage_1": status, "variables": n + m,
                                          "constraints": int(a_ub.shape[0]), "surrogate_margin": margin}
            rounds.append(round_info)
            if status == "INFEASIBLE":
                full = budget.run(_apply(inp, base, levers, upper, settings))
                check = verify(inp, full, cap)
                if check["status"] == "PASS" and not np.allclose(x0, upper):
                    x0 = upper.copy()  # the linear model was too pessimistic: re-linearise at the full-lever point
                    continue
                mode = settings.get("capex_deferral", {}).get("mode")
                note = (" Capex is deferred, not cancelled, so the full-lever point moves spend later rather than "
                        "maximising every month." if mode == "defer" else "")
                return {**head, "solution_status": "INFEASIBLE", "solver_status": "INFEASIBLE_SURROGATE",
                        "verification_status": "FAIL", "optimality_claim": "NO_VALID_CANDIDATE",
                        "outcome": "NO_FEASIBLE_IN_SURROGATE", "infeasibility_claim": "NO_FEASIBLE_IN_SURROGATE",
                        "values": None, "objective_value": None,
                        "explanation": (
                            f"The linear model of the {n} allowed lever values has no point that keeps every entity "
                            f"at or above its cash floor with at most {cap:,.2f} of facility, and the engine run with "
                            f"every lever at its maximum still shows {check['breach_count']} entity-months below the "
                            f"floor and a peak of {check['unfunded_shortfall_peak']:,.2f} unfunded. This is the "
                            "surrogate's verdict, not a proof that no plan exists. The constraint was not relaxed."
                            + note),
                        "verification": check, "lp": {"rounds": rounds}, "resource_usage": usage(rounds)}
            if status == "TIME_LIMIT":
                return stop("TIME_LIMIT", rounds, check)
            if status != "OPTIMAL":
                return {**head, "solution_status": "ERROR", "solver_status": status if status == "UNBOUNDED"
                        else "ERROR", "verification_status": "NOT_RUN", "optimality_claim": "UNKNOWN",
                        "outcome": "NO_VERIFIED_CANDIDATE", "values": None, "objective_value": None,
                        "explanation": f"HiGHS stopped with status {res.status}: {res.message}",
                        "verification": None, "lp": {"rounds": rounds}, "resource_usage": usage(rounds)}
            best = float(res.fun)
            if objective != "min_intervention_amount":  # tie-break: the least intervention reaching the optimum
                tie_row = np.concatenate([c1, np.zeros(m)])[None, :]
                tol = 1e-7 * max(1.0, abs(best))
                res2 = _solve(np.concatenate([weights, np.zeros(m)]), np.vstack([a_ub, tie_row]),
                              np.concatenate([b_ub, [best + tol]]), bounds, budget.remaining())
                round_info["stage_2"] = _status(res2)
                if _status(res2) == "OPTIMAL":
                    res = res2
            x = np.clip(np.round(res.x[:n], 6), 0.0, upper)
            values = _values(levers, x)
            result = run(_apply(inp, base, levers, x, settings))
            budget.evaluations += 1
            check = verify(inp, result, cap)
            round_info["verification"] = check["status"]
            if check["status"] == "PASS":
                value = objective_value(objective, inp, base, result, values, weights_by_kind, window)
                dx = x - x0
                if objective == "min_intervention_amount":
                    lp_value = float(weights @ x)
                elif objective == "min_ebitda_disruption":  # the linear model's EBITDA change from the base
                    lp_value = abs(float(_e0 + ejac @ dx) - _ebitda(base, window))
                else:  # the linear model's U at the last month, less the opening facility it adds back
                    last = [i * len(periods) + len(periods) - 1 for i in range(len(entities))]
                    lp_value = float((u0[last] + jac[last, :] @ dx).sum() - opening_facility[last].sum())
                gap = value - lp_value
                tol = max(1.0, 0.01 * abs(value - (objective_value(objective, inp, base, base, {}, weights_by_kind,
                                                                     window))))
                return {
                    **head, "solution_status": "OPTIMAL", "solver_status": "OPTIMAL_SURROGATE",
                    "verification_status": "PASS", "optimality_claim": "SURROGATE_OPTIMUM_FINANCE_VERIFIED",
                    "outcome": "VERIFIED_FEASIBLE", "values": values, "objective_value": value,
                    "lever_total": float(x.sum()),
                    "explanation": (
                        f"Verified feasible option from {n} lever values ({', '.join(sorted(settings))}). The engine "
                        "is linear in these levers apart from the tax floor and the interest on facility balances, "
                        "so the LP was built from finite differences on the engine (one run per lever) and solved "
                        "with HiGHS"
                        + (f", re-linearised {round_no - 1} time(s) around the solution with the surrogate's floors "
                           f"tightened by {margin:,.2f}" if round_no > 1 else "")
                        + f". Re-run through the engine: every entity at or above its floor in all {len(periods)} "
                        f"months, nothing unfunded, facility peak {check['max_facility_drawn']:,.2f} within "
                        f"{cap:,.2f}, all tie-out checks pass. It is the optimum of the linear surrogate, not a "
                        "proven global optimum of the financial model. Constraints were not relaxed."),
                    "verification": check, "kpis_after": check["kpis"], "result_input_hash": result.input_hash,
                    "objective_parity": {"lp_predicted": lp_value, "verified": value, "gap": gap, "tolerance": tol,
                                         "status": "PASS" if abs(gap) <= tol else "GAP_DISCLOSED",
                                         "displayed": "verified (engine re-run)"},
                    "lp": {"rounds": rounds, "objective_value_lp": best}, "resource_usage": usage(rounds),
                }
            # the re-run did not verify: re-linearise around this point and tighten the surrogate's floors by the
            # observed miss (the true floor stays the test; a tighter surrogate is conservative, never a relaxation)
            miss = max([b["floor"] - b["closing_cash"] for b in check["cash_floor_breaches"]] +
                       [check["unfunded_shortfall_peak"], 0.0])
            margin = max(2.0 * margin, 1.5 * miss + 1.0)
            x0 = x
    except _Stop as exc:
        return stop(exc.reason, rounds, check)
    return {**head, "solution_status": "ERROR", "solver_status": "OPTIMAL_SURROGATE",
            "verification_status": "FAIL", "optimality_claim": "NO_VALID_CANDIDATE", "outcome": "NO_VERIFIED_CANDIDATE",
            "values": None, "objective_value": None,
            "explanation": f"the linear model did not verify against the engine within {MAX_ROUNDS} rounds; "
                           "no unverified answer is returned", "verification": check, "lp": {"rounds": rounds},
            "resource_usage": usage(rounds)}
